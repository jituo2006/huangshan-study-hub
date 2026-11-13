#include <rtthread.h>
#include <rtdevice.h>
#include "lvgl.h"
#include "study_wrist.h"
void study_screen_apply(int on)
{
#ifdef STUDY_USING_WRIST
    static int displayed=1;
    static uint8_t restore_brightness=50;
    static rt_device_t lcd;
    if(!lcd) {
        lcd=rt_device_find("lcd");
        /* SDK queues this query; persistent storage remains valid after return. */
        if(lcd)rt_device_control(lcd,RTGRAPHIC_CTRL_GET_BRIGHTNESS_ASYNC,&restore_brightness);
    }
    if(!lcd || displayed==on)return;
    uint8_t brightness=on?(restore_brightness?restore_brightness:50):0;
    if(rt_device_control(lcd,RTGRAPHIC_CTRL_SET_BRIGHTNESS,&brightness)!=RT_EOK) {
        rt_kprintf("[wrist] brightness request failed\n");return;
    }
    displayed=on;
    lv_indev_t *input=NULL;
    while((input=lv_indev_get_next(input))) {
        lv_indev_reset(input,NULL);
        if(on)lv_indev_wait_release(input);
        lv_indev_enable(input,on!=0);
    }
    rt_kprintf("[wrist] screen %s requested\n",on?"on":"off");
#else
    (void)on;
#endif
}
