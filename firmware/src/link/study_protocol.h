#ifndef STUDY_PROTOCOL_H
#define STUDY_PROTOCOL_H
#include <stddef.h>
#include "cJSON.h"
#define STUDY_FRAME_BYTES 4096
struct study_decoder {
    char data[STUDY_FRAME_BYTES];
    size_t size;
    unsigned int started_ms, rejected;
    int dropping;
};
void study_decoder_expire(struct study_decoder *d, unsigned int now_ms);
/* Complete validated frame is owned by the caller; one byte at a time. */
cJSON *study_decoder_feed(struct study_decoder *d, unsigned char byte, unsigned int now_ms);
int study_envelope_valid(const cJSON *root);
#endif
