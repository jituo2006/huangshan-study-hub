/* GATT/advertising API usage follows SiFli SDK v2.5.1 example/ble/peripheral
 * (Apache-2.0). Service UUIDs, buffering and link state are StudyHub code. */
#include "study_ble.h"
#include <rtthread.h>
#include <string.h>
#include "bf0_ble_gap.h"
#include "bf0_sibles.h"
#include "bf0_sibles_advertising.h"

/* SiFli takes the BLE wire (little-endian) representation of the UUIDs. */
#define STUDY_UUID(part) {0xac,0x54,0xa8,0xf5,0x98,0xf1,0x7c,0xa4,0xcb,0x4d,0x5f,0x6f,part,0xc0,0x82,0x78}
#define SERIAL_UUID_16(value) {((uint8_t)((value)&0xff)),((uint8_t)((value)>>8))}
#define STUDY_ADV_NAME "StudyHub"
#define NO_CONNECTION 0xff

enum { SVC, RX_DECL, RX_VALUE, TX_DECL, TX_VALUE, TX_CCCD, ATTR_COUNT };
static uint8_t service_uuid[ATT_UUID_128_LEN] = STUDY_UUID(0);
BLE_GATT_SERVICE_DEFINE_128(study_att_db)
{
    BLE_GATT_SERVICE_DECLARE(SVC, SERIAL_UUID_16_PRI_SERVICE, BLE_GATT_PERM_READ_ENABLE),
    BLE_GATT_CHAR_DECLARE(RX_DECL, SERIAL_UUID_16_CHARACTERISTIC, BLE_GATT_PERM_READ_ENABLE),
    BLE_GATT_CHAR_VALUE_DECLARE(RX_VALUE, STUDY_UUID(1), BLE_GATT_PERM_WRITE_REQ_ENABLE,
                                BLE_GATT_VALUE_PERM_UUID_128 | BLE_GATT_VALUE_PERM_RI_ENABLE, STUDY_BLE_CHUNK_BYTES),
    BLE_GATT_CHAR_DECLARE(TX_DECL, SERIAL_UUID_16_CHARACTERISTIC, BLE_GATT_PERM_READ_ENABLE),
    BLE_GATT_CHAR_VALUE_DECLARE(TX_VALUE, STUDY_UUID(2), BLE_GATT_PERM_NOTIFY_ENABLE,
                                BLE_GATT_VALUE_PERM_UUID_128 | BLE_GATT_VALUE_PERM_RI_ENABLE, STUDY_BLE_CHUNK_BYTES),
    BLE_GATT_DESCRIPTOR_DECLARE(TX_CCCD, SERIAL_UUID_16_CLIENT_CHAR_CFG,
                                BLE_GATT_PERM_READ_ENABLE | BLE_GATT_PERM_WRITE_REQ_ENABLE,
                                BLE_GATT_VALUE_PERM_RI_ENABLE, 2),
};
SIBLES_ADVERTISING_CONTEXT_DECLAR(study_adv);

struct rx_chunk {
    uint32_t epoch;
    uint8_t len;
    unsigned char data[STUDY_BLE_CHUNK_BYTES];
};
static rt_mq_t rx;
static sibles_hdl service;
/* These small fields are shared by the SDK BLE task and the application worker. */
static volatile uint8_t conn_idx = NO_CONNECTION, subscribed, start_pending, overflow;
static volatile uint32_t epoch;
static volatile int advertising_status=-1;
static uint8_t cccd_value[2];

static uint8_t *get_value(uint8_t conn, uint8_t idx, uint16_t *len)
{
    *len=0;
    if(conn!=conn_idx || idx!=TX_CCCD)return NULL;
    cccd_value[0]=subscribed?1:0;cccd_value[1]=0;*len=2;
    return cccd_value;
}
static uint8_t set_value(uint8_t conn, sibles_set_cbk_t *value)
{
    if(!rx || conn!=conn_idx)return 0;
    if(value->idx==TX_CCCD && value->len==2) {
        uint8_t enabled=value->value[0]&1;
        if(enabled!=subscribed) {subscribed=enabled;epoch++;}
    } else if(value->idx==RX_VALUE && subscribed && !overflow && value->len>0 && value->len<=STUDY_BLE_CHUNK_BYTES) {
        struct rx_chunk chunk={.epoch=epoch,.len=(uint8_t)value->len};
        memcpy(chunk.data,value->value,chunk.len);
        if(rt_mq_send(rx,&chunk,sizeof(chunk))!=RT_EOK) {overflow=1;epoch++;}
    }
    return 0;
}
static int on_ble_event(uint16_t event, uint8_t *data, uint16_t len, uint32_t context)
{
    (void)len;(void)context;
    if(event==BLE_POWER_ON_IND)start_pending=1;
    else if(event==BLE_GAP_CONNECTED_IND) {
        conn_idx=((ble_gap_connect_ind_t*)data)->conn_idx;subscribed=0;overflow=0;epoch++;
    } else if(event==BLE_GAP_DISCONNECTED_IND && ((ble_gap_disconnected_ind_t*)data)->conn_idx==conn_idx) {
        conn_idx=NO_CONNECTION;subscribed=0;overflow=0;epoch++;
    }
    return 0;
}
BLE_EVENT_REGISTER(on_ble_event, NULL);

static uint8_t on_advertising(uint8_t event, void *context, void *data)
{
    (void)context;
    if(event==SIBLES_ADV_EVT_ADV_STARTED)advertising_status=((sibles_adv_evt_startted_t*)data)->status;
    return 0;
}
static void start_service(void)
{
    sibles_advertising_para_t adv={0};
    BLE_GATT_SERVICE_INIT_128(cfg, study_att_db, ATTR_COUNT,
                              BLE_GATT_SERVICE_PERM_NOAUTH | BLE_GATT_SERVICE_PERM_UUID_128,
                              service_uuid);
    service=sibles_register_svc_128(&cfg);
    if(!service) {rt_kprintf("[studyhub] BLE service registration failed\n");return;}
    sibles_register_cbk(service,get_value,set_value);
    adv.own_addr_type=GAPM_STATIC_ADDR;
    adv.config.adv_mode=SIBLES_ADV_CONNECT_MODE;
    adv.config.mode_config.conn_config.interval=0x30;
    adv.config.mode_config.conn_config.duration=0;
    adv.config.is_auto_restart=1;
    adv.config.max_tx_pwr=0x7f;
    adv.evt_handler=on_advertising;
    /* A complete 128-bit UUID fits in advertising; the name goes in scan response. */
    adv.adv_data.completed_uuid=rt_calloc(1,sizeof(sibles_adv_type_srv_uuid_t)+sizeof(sibles_adv_uuid_t));
    adv.rsp_data.completed_name=rt_calloc(1,sizeof(sibles_adv_type_name_t)+sizeof(STUDY_ADV_NAME));
    if(adv.adv_data.completed_uuid && adv.rsp_data.completed_name) {
        adv.adv_data.completed_uuid->count=1;
        adv.adv_data.completed_uuid->uuid_list[0].uuid_len=ATT_UUID_128_LEN;
        memcpy(adv.adv_data.completed_uuid->uuid_list[0].uuid.uuid_128,service_uuid,ATT_UUID_128_LEN);
        adv.rsp_data.completed_name->name_len=sizeof(STUDY_ADV_NAME)-1;
        memcpy(adv.rsp_data.completed_name->name,STUDY_ADV_NAME,sizeof(STUDY_ADV_NAME)-1);
        int rc=sibles_advertising_init(study_adv,&adv);
        if(rc==SIBLES_ADV_NO_ERR)rc=sibles_advertising_start(study_adv);
        rt_kprintf("[studyhub] BLE start result=%d\n",rc);
    } else rt_kprintf("[studyhub] BLE advertising allocation failed\n");
    rt_free(adv.adv_data.completed_uuid);rt_free(adv.rsp_data.completed_name);
}
static void drop_link(void)
{
    uint8_t conn=conn_idx;
    if(conn!=NO_CONNECTION) {
        ble_gap_disconnect_t params={.conn_idx=conn,.reason=0x13};
        ble_gap_disconnect(&params);
    }
}
int study_ble_init(void)
{
    rx=rt_mq_create("ble_rx",sizeof(struct rx_chunk),64,RT_IPC_FLAG_FIFO);
    if(!rx)return -RT_ENOMEM;
    sifli_ble_enable();
    return RT_EOK;
}
void study_ble_pump(void)
{
    if(start_pending) {start_pending=0;start_service();}
    if(overflow==1) {overflow=2;drop_link();}
    if(advertising_status>=0) {
        int status=advertising_status;advertising_status=-1;
        rt_kprintf("[studyhub] BLE advertising status=%d\n",status);
    }
}
uint32_t study_ble_epoch(void) {return epoch;}
size_t study_ble_read(unsigned char out[STUDY_BLE_CHUNK_BYTES])
{
    struct rx_chunk chunk;
    while(rx && rt_mq_recv(rx,&chunk,sizeof(chunk),0)==RT_EOK) {
        if(chunk.epoch==epoch && subscribed && !overflow) {
            memcpy(out,chunk.data,chunk.len);return chunk.len;
        }
    }
    return 0;
}
int study_ble_write(const unsigned char *data,size_t size)
{
    uint32_t starting_epoch=epoch,started=rt_tick_get_millisecond();
    while(size && subscribed && !overflow && starting_epoch==epoch) {
        uint16_t len=size>STUDY_BLE_CHUNK_BYTES?STUDY_BLE_CHUNK_BYTES:(uint16_t)size;
        sibles_value_t value={.hdl=service,.idx=TX_VALUE,.len=len,.value=(uint8_t*)data};
        int sent=sibles_write_value(conn_idx,&value);
        if(sent==len) {data+=len;size-=len;continue;}
        /* A zero result means this fragment was not queued. Never replay a
         * fragment already accepted, and never retry a complete grade frame. */
        if(sent!=0 || (uint32_t)(rt_tick_get_millisecond()-started)>1500)break;
        rt_thread_mdelay(10);
    }
    if(size && starting_epoch==epoch)drop_link();
    return size?-RT_ERROR:RT_EOK;
}
