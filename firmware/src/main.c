/* Course starter entry evolved into the single LVGL-owning UI thread. */
#include "rtthread.h"
#include "littlevgl2rtt.h"
#include "app/study_model.h"
#include "motion/study_wrist.h"

int main(void)
{
    rt_err_t ret;

    rt_kprintf("[studyhub] studyhub-0.4 / SDK 2.5.1 / LVGL v9 / BLE + UART\n");
    ret = study_app_init();
    if (ret != RT_EOK) {
        rt_kprintf("[studyhub] app init failed: %d\n", ret);
        return ret;
    }
    ret = littlevgl2rtt_init("lcd");
    if (ret != RT_EOK) {
        rt_kprintf("[studyhub] LCD init failed: %d\n", ret);
        return ret;
    }
    study_ui_init();
    if(study_motion_init()!=RT_EOK)rt_kprintf("[wrist] thread unavailable; gesture disabled\n");
    rt_kprintf("[studyhub] UI ready 390x450 / UART1 1000000\n");
    for (;;) {
        study_ui_update();
        lv_timer_handler();
        rt_thread_mdelay(10);
    }
}
