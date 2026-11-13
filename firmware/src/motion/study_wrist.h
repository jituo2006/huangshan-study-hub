#ifndef STUDY_WRIST_H
#define STUDY_WRIST_H
#include <stdint.h>
#define STUDY_WRIST_COOLDOWN_MS 3000u
struct study_wrist_gate { uint32_t counter, accepted_at; int seen, cooling; };
int study_wrist_accept(struct study_wrist_gate *s, int gesture, uint32_t counter, uint32_t now);
int study_motion_init(void);
/* UI thread only: logical black screen with touch disabled, no system sleep. */
void study_screen_apply(int on);
#endif
