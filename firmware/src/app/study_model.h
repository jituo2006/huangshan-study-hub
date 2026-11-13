#ifndef STUDY_MODEL_H
#define STUDY_MODEL_H
#include <rtthread.h>

#define STUDY_TEXT_BYTES 1025
#define STUDY_ID_BYTES 97
enum study_action { STUDY_START = 1, STUDY_REVEAL, STUDY_GRADE, STUDY_END, STUDY_EXTRA, STUDY_WEATHER, STUDY_TODO_LIST, STUDY_TODO_CREATE, STUDY_TODO_COMPLETE, STUDY_SCREEN_TOGGLE };
enum study_link { STUDY_LINK_NONE, STUDY_LINK_UART, STUDY_LINK_BLE };
struct study_intent { int action; int rating; unsigned int revision; int version; char text[257], task_id[97]; };
struct study_task { char id[97],title[257]; int completed,version; };
struct study_snapshot {
    int screen_on;
    int connected, busy, confirmed_count, card_revision, cached_answer;
    enum study_link link;
    unsigned int revision;
    char state[24];
    char question[STUDY_TEXT_BYTES], answer[STUDY_TEXT_BYTES];
    char message[STUDY_TEXT_BYTES];
    char weather_text[STUDY_TEXT_BYTES];
    char weather_city[65],weather_temperature[16],weather_condition[40],weather_range[48],weather_updated[16];
    int weather_icon,weather_cached,weather_offline,weather_ready;
    struct study_task tasks[5];
    int task_count,task_total,task_completed,task_page,task_pages,task_revision;
    char task_date[48],task_message[128];
    int ratings[4];
    char intervals[4][48];
};
int study_app_init(void);
int study_app_post(int action, int rating, unsigned int revision);
int study_app_post_task(int action,int completed,const char *text,const char *id,int version,unsigned int revision);
int study_app_snapshot(struct study_snapshot *out);
void study_ui_init(void);
void study_ui_update(void);
#endif
