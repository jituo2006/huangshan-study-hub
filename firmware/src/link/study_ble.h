#ifndef STUDY_BLE_H
#define STUDY_BLE_H

#include <stddef.h>
#include <stdint.h>

#define STUDY_BLE_CHUNK_BYTES 20
#define STUDY_BLE_RX_BYTES 244

/* RX callbacks only enqueue bounded chunks. These functions run in study_link. */
int study_ble_init(void);
void study_ble_pump(void);
uint32_t study_ble_epoch(void);
size_t study_ble_read(unsigned char out[STUDY_BLE_RX_BYTES]);
int study_ble_write(const unsigned char *data, size_t size);

#endif
