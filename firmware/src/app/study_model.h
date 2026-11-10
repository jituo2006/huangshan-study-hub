#ifndef STUDY_MODEL_H
#define STUDY_MODEL_H
#include <rtthread.h>

#define STUDY_TEXT_BYTES 1025
#define STUDY_ID_BYTES 97
enum study_action { STUDY_START = 1, STUDY_REVEAL, STUDY_GRADE, STUDY_END };
enum study_link { STUDY_LINK_NONE, STUDY_LINK_UART, STUDY_LINK_BLE };
struct study_intent { int action; int rating; unsigned int revision; };
struct study_snapshot {
    int connected, busy, confirmed_count, card_revision, cached_answer;
    enum study_link link;
    unsigned int revision;
    char state[24];
    char question[STUDY_TEXT_BYTES], answer[STUDY_TEXT_BYTES];
    char message[STUDY_TEXT_BYTES];
    int ratings[4];
    char intervals[4][48];
};
int study_app_init(void);
int study_app_post(int action, int rating, unsigned int revision);
int study_app_snapshot(struct study_snapshot *out);
void study_ui_init(void);
void study_ui_update(void);
#endif
