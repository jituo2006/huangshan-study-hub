#ifndef STUDY_PANELS_H
#define STUDY_PANELS_H
#include "lvgl.h"
#include "study_model.h"
void study_panels_init(lv_obj_t *weather,lv_obj_t *todo,const lv_font_t *font,lv_event_cb_t back);
void study_panels_update(const struct study_snapshot *snapshot);
#endif
