/* Course starter entry evolved into the single LVGL-owning UI thread. */
#include "rtthread.h"
#include "littlevgl2rtt.h"
#include "app/study_model.h"

#ifdef STUDY_LCD_COLOR_TEST
#include <rtdevice.h>
#include "drv_lcd.h"

/* Follow SDK example/rt_driver. Keep the test pixels in SRAM and wait for each
 * DMA completion before reusing them. The shell remains available for diagnosis. */
static struct rt_semaphore color_sent;
ALIGN(4) static uint16_t color_pixels[LCD_HOR_RES_MAX * 10];

static rt_err_t color_done(rt_device_t device, void *buffer)
{
    (void)device;(void)buffer;
    rt_sem_release(&color_sent);
    return RT_EOK;
}

static int lcd_color_test(void)
{
    rt_device_t lcd=rt_device_find("lcd");
    struct rt_device_graphic_info info;
    const uint16_t colors[]={0xf800,0x07e0,0x001f};
    uint16_t format=RTGRAPHIC_PIXEL_FORMAT_RGB565;
    uint8_t brightness=100;
    int y,i;
    rt_kprintf("[studyhub] RAW LCD COLOR TEST / SRAM RGB565 / shell enabled\n");
    if(!lcd || rt_device_open(lcd,RT_DEVICE_OFLAG_RDWR)!=RT_EOK)return -RT_ERROR;
    if(rt_device_control(lcd,RTGRAPHIC_CTRL_GET_INFO,&info)!=RT_EOK)return -RT_ERROR;
    rt_kprintf("[studyhub] LCD %ux%u bpp=%u align=%u\n",
               info.width,info.height,info.bits_per_pixel,info.draw_align);
    if(info.width!=LCD_HOR_RES_MAX || info.height!=LCD_VER_RES_MAX ||
       info.height%30 || !rt_graphix_ops(lcd)->draw_rect_async)return -RT_ERROR;
    if(rt_device_control(lcd,RTGRAPHIC_CTRL_SET_BUF_FORMAT,&format)!=RT_EOK)return -RT_ERROR;
    rt_sem_init(&color_sent,"rgb_done",0,RT_IPC_FLAG_FIFO);
    rt_device_set_tx_complete(lcd,color_done);
    for(y=0;y<info.height;y+=10) {
        for(i=0;i<LCD_HOR_RES_MAX*10;i++)color_pixels[i]=colors[y/(info.height/3)];
        mpu_dcache_clean((uint32_t *)color_pixels,sizeof(color_pixels));
        rt_graphix_ops(lcd)->set_window(0,y,info.width-1,y+9);
        rt_graphix_ops(lcd)->draw_rect_async((const char *)color_pixels,0,y,info.width-1,y+9);
        if(rt_sem_take(&color_sent,rt_tick_from_millisecond(3000))!=RT_EOK) {
            rt_kprintf("[studyhub] RAW LCD transfer timeout at row %d\n",y);
            return -RT_ETIMEOUT;
        }
    }
    rt_device_control(lcd,RTGRAPHIC_CTRL_SET_BRIGHTNESS,&brightness);
    rt_device_control(lcd,RTGRAPHIC_CTRL_POWERON,RT_NULL);
    rt_kprintf("[studyhub] RAW LCD transfers complete; red/green/blue bands; brightness 100\n");
    return RT_EOK;
}
#endif

int main(void)
{
    rt_err_t ret;
#ifdef STUDY_LCD_COLOR_TEST
    ret=lcd_color_test();
    rt_kprintf("[studyhub] RAW LCD test result=%d\n",ret);
    return ret;
#endif
    rt_kprintf("[studyhub] studyhub-0.4 / SDK 2.5.1 / LVGL v9 / BLE + UART\n");
#ifndef LCD_CO5300_VSYNC_ENABLE
    rt_kprintf("[studyhub] CO5300 TE wait disabled\n");
#endif
#ifdef LCD_FB_USING_NONE
    rt_kprintf("[studyhub] LCD path: direct partial-buffer flush\n");
#endif
    ret=study_app_init();
    if(ret!=RT_EOK) {rt_kprintf("[studyhub] app init failed: %d\n",ret);return ret;}
    ret=littlevgl2rtt_init("lcd");
    if(ret!=RT_EOK) {rt_kprintf("[studyhub] LCD init failed: %d\n",ret);return ret;}
    study_ui_init();
    rt_kprintf("[studyhub] UI ready 390x450 / UART1 1000000\n");
    for(;;) {
        study_ui_update();
        lv_timer_handler();
        rt_thread_mdelay(10);
    }
}
