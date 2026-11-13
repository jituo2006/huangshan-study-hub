#include "study_wrist.h"
int study_wrist_accept(struct study_wrist_gate *s,int gesture,uint32_t counter,uint32_t now)
{
    if(gesture!=1 && gesture!=2)return 0;
    if(s->seen && s->counter==counter)return 0;
    s->seen=1;s->counter=counter;
    /* Consume events even while cooling: never replay an old gesture later. */
    if(s->cooling && (uint32_t)(now-s->accepted_at)<STUDY_WRIST_COOLDOWN_MS)return 0;
    s->cooling=1;s->accepted_at=now;return 1;
}
