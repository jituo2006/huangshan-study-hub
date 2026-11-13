#include "study_wrist.h"
#include <assert.h>
#include <stdio.h>
int main(void)
{
    struct study_wrist_gate s={0};
    assert(!study_wrist_accept(&s,0,0,0));
    assert(!study_wrist_accept(&s,3,1,0));
    assert(study_wrist_accept(&s,1,1,100));
    assert(!study_wrist_accept(&s,1,1,4000)); /* Duplicate event. */
    assert(!study_wrist_accept(&s,2,2,3099));
    assert(!study_wrist_accept(&s,2,2,3100)); /* Cooldown event cannot be replayed. */
    assert(study_wrist_accept(&s,2,3,3100)); /* Exact 3-second boundary. */
    assert(!study_wrist_accept(&s,1,4,3200));
    assert(study_wrist_accept(&s,1,5,6100));
    s=(struct study_wrist_gate){0};
    assert(study_wrist_accept(&s,1,UINT32_MAX,UINT32_MAX-1000));
    assert(!study_wrist_accept(&s,2,0,1000));
    assert(study_wrist_accept(&s,2,1,2000)); /* Counter and clock rollover. */
    puts("Wrist gate: 12 native checks passed; classifier/hardware not tested.");
    return 0;
}
