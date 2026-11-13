/* Hardware/API references: SDK v2.5.1 example/rt_device/sensor and
 * example/pm/raise_wrist. Uses the SDK bundled CWM raise/lower classifier.
 * Use SDK's ST low-level driver directly: sensor polling wrapper discards I/O errors. */
#include <rtthread.h>
#include <rtdevice.h>
#include "bf0_hal.h"
#include "drv_io.h"
#include "study_wrist.h"
#include "app/study_model.h"
#ifdef STUDY_USING_WRIST
#include "lsm6dsl.h"
#include "cwm_motion.h"
extern cwm_gesture_info_t g_gesture_info;
extern void cwm_all_fifo_data_input(void *buf,int16_t len,uint64_t ts_ns);
extern uint64_t CWM_OS_GetTimeNs(void);
static struct rt_i2c_bus_device *bus;
static LSM6DSL_Object_t imu;
static int32_t bus_ok(void) {return 0;}
static int32_t tick_ms(void) {return (int32_t)rt_tick_get_millisecond();}
static int32_t read_reg(uint16_t addr,uint16_t reg,uint8_t *data,uint16_t len)
{
    uint8_t r=(uint8_t)reg;
    struct rt_i2c_msg m[2]={
        {.addr=addr,.flags=RT_I2C_WR,.len=1,.buf=&r},
        {.addr=addr,.flags=RT_I2C_RD,.len=len,.buf=data}};
    return rt_i2c_transfer(bus,m,2)==2?0:-1;
}
static int32_t write_reg(uint16_t addr,uint16_t reg,uint8_t *data,uint16_t len)
{
    uint8_t b[17];struct rt_i2c_msg m={.addr=addr,.flags=RT_I2C_WR,.len=(uint16_t)(len+1),.buf=b};
    if(len>16)return -1;
    b[0]=(uint8_t)reg;rt_memcpy(b+1,data,len);
    return rt_i2c_transfer(bus,&m,1)==1?0:-1;
}
static void motion_worker(void *unused)
{
    struct study_wrist_gate gate={0};LSM6DSL_Axes_t a;unsigned failures=0;
    LSM6DSL_IO_t io={.Init=bus_ok,.DeInit=bus_ok,.BusType=LSM6DSL_I2C_BUS,
        .Address=0x6a,.WriteReg=write_reg,.ReadReg=read_reg,.GetTick=tick_ms};
    uint8_t id=0;(void)unused;
    HAL_PIN_Set(PAD_PA40,I2C3_SCL,PIN_PULLUP,1);
    HAL_PIN_Set(PAD_PA39,I2C3_SDA,PIN_PULLUP,1);
    BSP_GPIO_Set(30,1,1);rt_thread_mdelay(10);
    bus=(struct rt_i2c_bus_device *)rt_device_find("i2c3");
    if(!bus || LSM6DSL_RegisterBusIO(&imu,&io)!=0 || LSM6DSL_ReadID(&imu,&id)!=0 || id!=0x6a ||
       LSM6DSL_Init(&imu)!=0 || LSM6DSL_ACC_Enable(&imu)!=0 ||
       LSM6DSL_ACC_SetOutputDataRate(&imu,52)!=0) {
        rt_kprintf("[wrist] IMU init failed; gesture disabled\n");return;
    }
    /* cyewee_algo_init is registered by SDK INIT_PRE_APP_EXPORT; do not init twice.
     * Match the default example: accelerometer only, no USING_GYRO_SENSOR ABI change. */
    rt_kprintf("[wrist] CWM raise/lower ready; cooldown 3000 ms\n");
    for(;;) {
        if(LSM6DSL_ACC_GetAxes(&imu,&a)!=0) {
            if(++failures==1)rt_kprintf("[wrist] IMU read failed; input skipped\n");
        } else {
            gsensors_data_t sample={0};
            sample.acce_data[0]=a.x/1000.0f*9.807f;
            sample.acce_data[1]=a.y/1000.0f*9.807f;
            sample.acce_data[2]=a.z/1000.0f*9.807f;
            failures=0;
            if(a.x || a.y || a.z) {
                /* One fresh measurement per 20 ms; never fabricate a FIFO by
                 * repeatedly reading the same output registers back-to-back. */
                cwm_all_fifo_data_input(&sample,1,CWM_OS_GetTimeNs());
                if(study_wrist_accept(&gate,g_gesture_info.gesture,g_gesture_info.counter,
                                     (uint32_t)rt_tick_get_millisecond())) {
                    int ret=study_app_post(STUDY_SCREEN_TOGGLE,0,0);
                    rt_kprintf("[wrist] gesture event queued=%d\n",ret==RT_EOK);
                }
                g_gesture_info.gesture=0;
            }
        }
        rt_thread_mdelay(20);
    }
}
#endif
int study_motion_init(void)
{
#ifdef STUDY_USING_WRIST
    rt_thread_t t=rt_thread_create("study_imu",motion_worker,RT_NULL,3072,23,10);
    return t?rt_thread_startup(t):-RT_ENOMEM;
#else
    return RT_EOK;
#endif
}
