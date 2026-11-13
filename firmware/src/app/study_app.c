#include "study_model.h"
#include "study_protocol.h"
#include "study_ble.h"
#include "bf0_hal.h"
#include <rtdevice.h>
#include <string.h>
#include <stdio.h>

static struct study_snapshot model;
static struct study_decoder uart_decoder, ble_decoder;
static rt_mq_t intents, snapshots;
static rt_device_t uart;
static char session[97], device_instance[40], review_session[97], card_id[97];
static char pending_id[97], pending_op[32];
static unsigned int sequence, last_rx, pending_at, snapshot_revision;
static uint32_t ble_epoch;

static unsigned int now_ms(void) { return (unsigned int)rt_tick_get_millisecond(); }
static const cJSON *item(const cJSON *r,const char *key) { return cJSON_GetObjectItemCaseSensitive(r,key); }
static int eq(const cJSON *r,const char *key,const char *value)
{ const cJSON *v=item(r,key);return cJSON_IsString(v) && !strcmp(v->valuestring,value); }
static int copy_text(char *out,size_t cap,const cJSON *v)
{ if(!cJSON_IsString(v)||strlen(v->valuestring)>=cap)return 0;strcpy(out,v->valuestring);return 1; }
static void publish(void)
{
    struct study_snapshot old;
    model.revision++;
    if(rt_mq_send(snapshots,&model,sizeof(model))!=RT_EOK) {
        rt_mq_recv(snapshots,&old,sizeof(old),0);
        rt_mq_send(snapshots,&model,sizeof(model));
    }
}
static void send_json(cJSON *r)
{
    char *s=cJSON_PrintUnformatted(r);
    if(s) {
        size_t n=strlen(s);
        if(n<STUDY_FRAME_BYTES) {
            if(model.link==STUDY_LINK_BLE) {
                /* cJSON has a terminator byte; use it for LF in the outgoing frame. */
                s[n]='\n';study_ble_write((unsigned char*)s,n+1);
            } else if(model.link==STUDY_LINK_UART) {
                rt_device_write(uart,0,s,n);rt_device_write(uart,0,"\n",1);
            }
        }
        cJSON_free(s);
    }
    cJSON_Delete(r);
}
static cJSON *envelope(const char *type,const char *op,const char *id)
{
    cJSON *r=cJSON_CreateObject();
    cJSON_AddNumberToObject(r,"v",1);cJSON_AddStringToObject(r,"type",type);
    cJSON_AddStringToObject(r,"session",session);cJSON_AddStringToObject(r,"op",op);
    if(id)cJSON_AddStringToObject(r,"request_id",id);
    return r;
}
static void apply_view(const cJSON *view)
{
    struct study_snapshot next=model;
    char next_review[97],next_card[97];
    const cJSON *v,*ratings;int i;
    if(!cJSON_IsObject(view) || !copy_text(next.state,sizeof(next.state),item(view,"state")) ||
       !copy_text(next_review,sizeof(next_review),item(view,"review_session")) ||
       !copy_text(next_card,sizeof(next_card),item(view,"card_id")))return;
    next.question[0]=next.answer[0]=next.message[0]=0;
    memset(next.ratings,0,sizeof(next.ratings));memset(next.intervals,0,sizeof(next.intervals));
    if((v=item(view,"question")) && !copy_text(next.question,sizeof(next.question),v))return;
    if((v=item(view,"answer")) && !copy_text(next.answer,sizeof(next.answer),v))return;
    if((v=item(view,"message")) && !copy_text(next.message,sizeof(next.message),v))return;
    v=item(view,"card_revision");if(!cJSON_IsNumber(v)||v->valuedouble<0||v->valuedouble>2147483647||v->valuedouble!=v->valueint)return;
    next.card_revision=v->valueint;
    v=item(view,"confirmed_count");if(!cJSON_IsNumber(v)||v->valuedouble<0||v->valuedouble>2147483647||v->valuedouble!=v->valueint)return;
    next.confirmed_count=v->valueint;
    ratings=item(view,"ratings");
    if(ratings && (!cJSON_IsArray(ratings)||cJSON_GetArraySize(ratings)>4))return;
    for(i=0;i<cJSON_GetArraySize(ratings);i++) {
        const cJSON *r=cJSON_GetArrayItem(ratings,i);v=item(r,"rating");
        if(!cJSON_IsNumber(v)||v->valuedouble<1||v->valuedouble>4||v->valuedouble!=v->valueint)return;
        next.ratings[v->valueint-1]=1;
        if(!copy_text(next.intervals[v->valueint-1],48,item(r,"interval")))return;
    }
    next.cached_answer=!strcmp(next.state,"question") &&
        cJSON_IsTrue(item(view,"cached_answer")) && next.answer[0] &&
        cJSON_GetArraySize(ratings)>0;
    if(next.cached_answer && model.cached_answer && !strcmp(model.state,"answer") &&
       next.card_revision==model.card_revision && !strcmp(next_review,review_session) &&
       !strcmp(next_card,card_id))strcpy(next.state,"answer");
    model=next;strcpy(review_session,next_review);strcpy(card_id,next_card);
}
static void handle(cJSON *r, enum study_link link)
{
    const cJSON *p=item(r,"payload"),*v;
    if(model.link!=STUDY_LINK_NONE && model.link!=link)return;
    if(eq(r,"type","request") && eq(r,"op","system.hello")) {
        v=item(p,"protocol");if(!cJSON_IsNumber(v)||v->valuedouble!=1)return;
        if(strcmp(session,item(r,"session")->valuestring)) {
            strcpy(session,item(r,"session")->valuestring);pending_id[0]=0;snapshot_revision=0;
            model.busy=0;model.cached_answer=0;model.connected=1;strcpy(model.state,"idle");
            model.question[0]=model.answer[0]=model.message[0]=0;
        }
        last_rx=now_ms();model.connected=1;model.link=link;
        cJSON *reply=envelope("response","system.hello",item(r,"request_id")->valuestring);
        cJSON_AddStringToObject(reply,"status","ok");cJSON *body=cJSON_AddObjectToObject(reply,"payload");
        cJSON_AddNumberToObject(body,"protocol",1);cJSON_AddStringToObject(body,"firmware","studyhub-0.4");
        cJSON_AddNumberToObject(body,"ble_rx_bytes",STUDY_BLE_RX_BYTES);
        cJSON_AddStringToObject(body,"device_instance",device_instance);
        cJSON *caps=cJSON_AddArrayToObject(body,"capabilities");cJSON_AddItemToArray(caps,cJSON_CreateString("anki"));
        cJSON_AddItemToArray(caps,cJSON_CreateString("anki.local-reveal"));
        send_json(reply);publish();return;
    }
    if(!session[0] || !eq(r,"session",session))return;
    last_rx=now_ms();model.connected=1;
    if(eq(r,"type","request") && eq(r,"op","system.ping")) {
        cJSON *reply=envelope("response","system.ping",item(r,"request_id")->valuestring);
        cJSON_AddStringToObject(reply,"status","ok");cJSON *body=cJSON_AddObjectToObject(reply,"payload");
        cJSON_AddBoolToObject(body,"alive",1);send_json(reply);return;
    }
    if(eq(r,"type","event") && eq(r,"op","snapshot.updated") && !pending_id[0] && eq(p,"module","anki")) {
        v=item(p,"revision");if(!cJSON_IsNumber(v)||v->valuedouble<=snapshot_revision||v->valuedouble>4294967295.0)return;
        snapshot_revision=(unsigned int)v->valuedouble;apply_view(item(p,"view"));publish();return;
    }
    if(!eq(r,"type","response")||!pending_id[0]||!eq(r,"request_id",pending_id)||!eq(r,"op",pending_op))return;
    if(!strcmp(pending_op,"weather.get")) {
        if(eq(r,"status","ok")) {
            const cJSON *w=item(p,"result");
            copy_text(model.weather_text,sizeof(model.weather_text),item(w,"text"));
            model.weather_ready=copy_text(model.weather_city,sizeof(model.weather_city),item(w,"city"))&&
                copy_text(model.weather_temperature,sizeof(model.weather_temperature),item(w,"temperature"))&&
                copy_text(model.weather_condition,sizeof(model.weather_condition),item(w,"condition"))&&
                copy_text(model.weather_range,sizeof(model.weather_range),item(w,"high_low"))&&
                copy_text(model.weather_updated,sizeof(model.weather_updated),item(w,"updated"));
            model.weather_cached=cJSON_IsTrue(item(w,"cached"));model.weather_offline=cJSON_IsTrue(item(w,"offline"));
            v=item(w,"icon");model.weather_icon=cJSON_IsNumber(v)?v->valueint:5;
        }
        else {copy_text(model.weather_text,sizeof(model.weather_text),item(item(r,"error"),"message"));model.weather_offline=1;model.weather_cached=1;}
    }
    if(!strncmp(pending_op,"todo.",5)) {
        if(eq(r,"status","ok")) {
            const cJSON *result=item(p,"result"),*tasks=item(result,"tasks");
            int n=cJSON_GetArraySize(tasks);model.task_count=0;
            for(int i=0;i<n&&i<5;i++) {
                struct study_task *t=&model.tasks[i];const cJSON *task=cJSON_GetArrayItem(tasks,i);
                if(!copy_text(t->id,sizeof(t->id),item(task,"id"))||!copy_text(t->title,sizeof(t->title),item(task,"title")))break;
                t->completed=cJSON_IsTrue(item(task,"completed"));v=item(task,"version");t->version=cJSON_IsNumber(v)?v->valueint:0;
                model.task_count++;
            }
            v=item(result,"total");model.task_total=cJSON_IsNumber(v)?v->valueint:0;
            v=item(result,"completed");model.task_completed=cJSON_IsNumber(v)?v->valueint:0;
            v=item(result,"page");model.task_page=cJSON_IsNumber(v)?v->valueint:0;
            v=item(result,"pages");model.task_pages=cJSON_IsNumber(v)?v->valueint:1;
            copy_text(model.task_date,sizeof(model.task_date),item(result,"date"));
            model.task_message[0]=0;model.task_revision++;
        } else copy_text(model.task_message,sizeof(model.task_message),item(item(r,"error"),"message"));
    }
    apply_view(item(p,"view"));model.busy=0;pending_id[0]=0;
    if(!eq(r,"status","ok")) {
        const cJSON *e=item(r,"error");
        copy_text(model.message,sizeof(model.message),item(e,"message"));
        if(eq(r,"status","unknown"))strcpy(model.state,"unknown");
    }
    publish();
}
static void act(struct study_intent intent)
{
    const char *op; cJSON *r,*p;
    if(intent.action==STUDY_SCREEN_TOGGLE) {
        model.screen_on=!model.screen_on;publish();return;
    }
    if(!model.screen_on)return;
    /* A touch belongs to the exact snapshot shown on screen. In particular,
     * a delayed grade after reconnect must not apply to a different card. */
    if(intent.revision!=model.revision) {publish();return;}
    if(!model.connected||model.busy||pending_id[0])return;
    if(intent.action==STUDY_START) {if(strcmp(model.state,"idle")&&strcmp(model.state,"empty"))return;op="anki.start";}
    else if(intent.action==STUDY_EXTRA) {if(strcmp(model.state,"idle")&&strcmp(model.state,"empty"))return;op="anki.extra";}
    else if(intent.action==STUDY_WEATHER) {op="weather.get";}
    else if(intent.action==STUDY_TODO_LIST) {op="todo.list";}
    else if(intent.action==STUDY_TODO_CREATE) {op="todo.create";}
    else if(intent.action==STUDY_TODO_COMPLETE) {op="todo.complete";}
    else if(intent.action==STUDY_REVEAL) {
        if(strcmp(model.state,"question"))return;
        if(model.cached_answer) {
            strcpy(model.state,"answer");model.message[0]=0;publish();return;
        }
        op="anki.reveal";
    }
    else if(intent.action==STUDY_GRADE) {if(strcmp(model.state,"answer")||intent.rating<1||intent.rating>4||!model.ratings[intent.rating-1])return;op="anki.grade";}
    else if(intent.action==STUDY_END) {if(!strcmp(model.state,"unknown"))return;op="anki.end";}
    else return;
    snprintf(pending_id,sizeof(pending_id),"%s-%u",device_instance,++sequence);strcpy(pending_op,op);
    r=envelope("request",op,pending_id);p=cJSON_AddObjectToObject(r,"payload");
    if(intent.action==STUDY_REVEAL||intent.action==STUDY_GRADE||intent.action==STUDY_END)cJSON_AddStringToObject(p,"review_session",review_session);
    if(intent.action==STUDY_WEATHER)cJSON_AddBoolToObject(p,"refresh",1);
    if(intent.action==STUDY_EXTRA)cJSON_AddStringToObject(r,"operation_id",pending_id);
    if(intent.action==STUDY_TODO_LIST)cJSON_AddNumberToObject(p,"page",intent.rating);
    if(intent.action==STUDY_TODO_CREATE) {
        cJSON_AddStringToObject(p,"title",intent.text);cJSON_AddStringToObject(r,"operation_id",pending_id);
    }
    if(intent.action==STUDY_TODO_COMPLETE) {
        cJSON_AddStringToObject(p,"task_id",intent.task_id);cJSON_AddNumberToObject(p,"version",intent.version);
        cJSON_AddBoolToObject(p,"completed",intent.rating);cJSON_AddStringToObject(r,"operation_id",pending_id);
    }
    if(intent.action==STUDY_REVEAL||intent.action==STUDY_GRADE) {
        cJSON_AddStringToObject(p,"card_id",card_id);cJSON_AddNumberToObject(p,"card_revision",model.card_revision);
    }
    if(intent.action==STUDY_GRADE) {
        cJSON_AddNumberToObject(p,"rating",intent.rating);cJSON_AddStringToObject(r,"operation_id",pending_id);
        if(model.cached_answer)cJSON_AddBoolToObject(p,"reveal_before_grade",1);
    }
    model.busy=1;
    if(!strncmp(op,"todo.",5))model.task_message[0]=0;
    strcpy(model.message,intent.action==STUDY_GRADE?"Saving rating in Anki...":"Loading from Mac...");
    pending_at=now_ms();publish();send_json(r);
}
static void disconnect(void)
{
    model.connected=0;model.link=STUDY_LINK_NONE;model.busy=0;model.cached_answer=0;session[0]=0;
    if(pending_id[0]&&(!strcmp(pending_op,"anki.grade")||!strcmp(pending_op,"anki.extra")))strcpy(model.state,"unknown");
    strcpy(model.message,pending_id[0]?"Link lost. Check PC before continuing.":"Waiting for computer...");
    pending_id[0]=0;
    memset(&uart_decoder,0,sizeof(uart_decoder));memset(&ble_decoder,0,sizeof(ble_decoder));
    publish();
}
static void consume(struct study_decoder *decoder, enum study_link link, const unsigned char *data, size_t len)
{
    if(model.link!=STUDY_LINK_NONE && model.link!=link)return;
    for(size_t i=0;i<len;i++) {
        cJSON *r=study_decoder_feed(decoder,data[i],now_ms());
        if(r) {handle(r,link);cJSON_Delete(r);}
    }
}
static void worker(void *unused)
{
    unsigned char bytes[256];rt_size_t n;struct study_intent intent;(void)unused;
    for(;;) {
        study_ble_pump();
        uint32_t epoch=study_ble_epoch();
        if(ble_epoch!=epoch) {
            ble_epoch=epoch;memset(&ble_decoder,0,sizeof(ble_decoder));
            if(model.link==STUDY_LINK_BLE)disconnect();
        }
        /* Give BLE the first opportunity when both links are idle. */
        for(int i=0;i<64 && (n=study_ble_read(bytes))>0;i++) {
            if(ble_epoch!=study_ble_epoch())break;
            consume(&ble_decoder,STUDY_LINK_BLE,bytes,n);
        }
        n=rt_device_read(uart,0,bytes,sizeof(bytes));
        consume(&uart_decoder,STUDY_LINK_UART,bytes,n);
        study_decoder_expire(&uart_decoder,now_ms());study_decoder_expire(&ble_decoder,now_ms());
        if(model.connected && (unsigned int)(now_ms()-last_rx)>6000)disconnect();
        if(model.busy && (unsigned int)(now_ms()-pending_at)>15000) {
            model.busy=0;
            if(!strcmp(pending_op,"weather.get")||!strncmp(pending_op,"todo.",5)) {
                if(!strcmp(pending_op,"weather.get")){strcpy(model.weather_text,"Weather request timed out. Check Mac network.");model.weather_offline=1;model.weather_cached=1;}
                else strcpy(model.task_message,"Request timed out. Refresh before editing again.");
                pending_id[0]=0;
            } else {
                strcpy(model.state,"unknown");strcpy(model.message,"Result unknown. Check Anki on PC. No retry.");
            }
            publish();
        }
        if(rt_mq_recv(intents,&intent,sizeof(intent),0)==RT_EOK)act(intent);
        rt_thread_mdelay(5);
    }
}
int study_app_init(void)
{
    struct serial_configure config=RT_SERIAL_CONFIG_DEFAULT;rt_thread_t t;rt_err_t err;
    RNG_HandleTypeDef rng={0};uint32_t random[2];int i;
    intents=rt_mq_create("intent",sizeof(struct study_intent),4,RT_IPC_FLAG_FIFO);
    snapshots=rt_mq_create("snapshot",sizeof(struct study_snapshot),1,RT_IPC_FLAG_FIFO);
    if(!intents||!snapshots)return -RT_ENOMEM;
    rng.Instance=TRNG;
    if(HAL_RNG_Init(&rng)!=HAL_OK)return -RT_ERROR;
    for(i=0;i<2;i++) {
        if(HAL_RNG_Generate(&rng,&random[i],1)!=HAL_OK || HAL_RNG_Generate(&rng,&random[i],0)!=HAL_OK)return -RT_ERROR;
    }
    HAL_RNG_DeInit(&rng);
    snprintf(device_instance,sizeof(device_instance),"board-%08lx%08lx",(unsigned long)random[0],(unsigned long)random[1]);
    /* SDK 2.5.1 app_mem.c requires FINSH at compile time. Suspend its
     * receiver before this worker becomes the sole owner of console RX. */
    t=rt_thread_find(FINSH_THREAD_NAME);
    if(t)rt_thread_suspend(t);
    uart=rt_device_find("uart1");if(!uart)return -RT_ERROR;
    rt_device_set_rx_indicate(uart,RT_NULL);
    config.baud_rate=1000000;config.bufsz=4096;
    err=rt_device_control(uart,RT_DEVICE_CTRL_CONFIG,&config);if(err!=RT_EOK)return err;
    err=rt_device_open(uart,RT_DEVICE_OFLAG_RDWR|RT_DEVICE_FLAG_INT_RX);if(err!=RT_EOK)return err;
    uart->open_flag &= ~RT_DEVICE_FLAG_STREAM;
    if(study_ble_init()!=RT_EOK)rt_kprintf("[studyhub] BLE init failed; UART is available\n");
    model.screen_on=1;strcpy(model.state,"idle");strcpy(model.message,"Connect the computer bridge.");publish();
    t=rt_thread_create("study_link",worker,RT_NULL,12288,20,10);if(!t)return -RT_ENOMEM;
    return rt_thread_startup(t);
}
int study_app_post(int action,int rating,unsigned int revision)
{struct study_intent i={.action=action,.rating=rating,.revision=revision};return rt_mq_send(intents,&i,sizeof(i));}
int study_app_post_task(int action,int completed,const char *text,const char *id,int version,unsigned int revision)
{
    struct study_intent i={.action=action,.rating=completed,.revision=revision,.version=version};
    if(text){if(strlen(text)>=sizeof(i.text))return -RT_ERROR;strcpy(i.text,text);}
    if(id){if(strlen(id)>=sizeof(i.task_id))return -RT_ERROR;strcpy(i.task_id,id);}
    return rt_mq_send(intents,&i,sizeof(i));
}
int study_app_snapshot(struct study_snapshot *out)
{return rt_mq_recv(snapshots,out,sizeof(*out),0)==RT_EOK;}
