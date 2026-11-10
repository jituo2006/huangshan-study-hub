#include "study_model.h"
#include "lvgl.h"
#include <string.h>
#include <stdio.h>

LV_FONT_DECLARE(study_font_text_16)

/* 布局入口：study_ui_init()。所有 x/y/w/h 都是像素，屏幕为 390×450。
 * 原点是父控件的左上角，x 向右、y 向下。改按钮的位置和大小时找 button() 调用；
 * 改标题、配色、卡片区域时找对应注释。只改视觉参数不需要修改通信协议。 */
static lv_obj_t *status_label,*count_label,*card_text,*notice,*start,*reveal,*end_button,*ratings[4],*footer;
static lv_font_t display_font;
/* UI 线程持有的显示副本；真实复习状态由应用线程维护。 */
static struct study_snapshot current;
static void clicked(lv_event_t *e)
{
    /* user_data 是按钮绑定的动作。普通动作使用 STUDY_START 等枚举；
     * 11～14 代表 Anki 的 1～4 档评价（Again/Hard/Good/Easy）。
     * 改文案或按钮位置时保留动作编号，避免按钮文字与真实评价不一致。 */
    int value=(int)(rt_ubase_t)lv_event_get_user_data(e);
    if(current.busy||!current.connected)return;
    if(study_app_post(value>=10?STUDY_GRADE:value,value>=10?value-10:0,current.revision)==RT_EOK) {
        if(value==STUDY_REVEAL&&current.cached_answer)return;
        /* 回调只投递意图，不等待电脑响应。入队后立即禁用按钮，
         * 避免等待新快照期间的重复触摸；收到确认后由 update 恢复。 */
        current.busy=1;
        lv_obj_add_state(start,LV_STATE_DISABLED);lv_obj_add_state(reveal,LV_STATE_DISABLED);
        lv_obj_add_state(end_button,LV_STATE_DISABLED);
        for(int i=0;i<4;i++)lv_obj_add_state(ratings[i],LV_STATE_DISABLED);
        lv_label_set_text(notice,value>=10?"Saving rating in Anki...":"Loading from Mac...");
    }
}
static lv_obj_t *button(lv_obj_t *parent,int x,int y,int w,int h,const char *text,int action)
{
    /* 统一按钮外观：圆角 12px，背景色 0x1f6558，文字居中。
     * 这里的样式会影响所有按钮；仅改某一个按钮时在创建之后单独设置。 */
    lv_obj_t *b=lv_button_create(parent);lv_obj_set_pos(b,x,y);lv_obj_set_size(b,w,h);
    lv_obj_set_style_radius(b,12,0);lv_obj_set_style_bg_color(b,lv_color_hex(0x1f6558),0);
    lv_obj_t *l=lv_label_create(b);lv_label_set_text(l,text);lv_obj_center(l);
    lv_obj_add_event_cb(b,clicked,LV_EVENT_CLICKED,(void*)(rt_ubase_t)action);return b;
}
static void enable(lv_obj_t *b,int yes)
{if(yes)lv_obj_remove_state(b,LV_STATE_DISABLED);else lv_obj_add_state(b,LV_STATE_DISABLED);}
void study_ui_init(void)
{
    /* 整页样式：背景、默认文字色和中英文字体。标题使用独立的 24px 字体。 */
    lv_obj_t *screen=lv_screen_active();
    lv_obj_set_style_bg_color(screen,lv_color_hex(0x10221f),0);
    lv_obj_set_style_text_color(screen,lv_color_hex(0xe7f4ee),0);
    /* 保留 SDK 字体的现有字形，补齐常用汉字和标点。 */
    display_font=lv_font_source_han_sans_sc_16_cjk;
    display_font.fallback=&study_font_text_16;
    display_font.line_height=LV_MAX(display_font.line_height,study_font_text_16.line_height);
    lv_obj_set_style_text_font(screen,&display_font,0);
    lv_obj_remove_flag(screen,LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_t *title=lv_label_create(screen);lv_label_set_text(title,"StudyHub / ANKI");lv_obj_set_pos(title,20,16);
    lv_obj_set_style_text_font(title,&lv_font_montserrat_24,0);
    /* 顶部状态行：左边电脑连接，右边本轮已确认张数。 */
    status_label=lv_label_create(screen);lv_obj_set_pos(status_label,20,50);
    count_label=lv_label_create(screen);lv_obj_set_pos(count_label,270,50);
    /* 词卡容器：左 16、上 78、宽 358、高 216。文字是卡片的子控件，
     * 322px 是内部文字宽度；调整容器宽度时一并检查文字宽度和留白。
     * 整个屏幕不滚动，长词卡内容可在卡片区域内滚动。 */
    lv_obj_t *card=lv_obj_create(screen);lv_obj_set_pos(card,16,78);lv_obj_set_size(card,358,216);
    lv_obj_set_style_bg_color(card,lv_color_hex(0xf1f3e8),0);lv_obj_set_style_text_color(card,lv_color_hex(0x142c25),0);
    lv_obj_set_style_border_width(card,0,0);lv_obj_set_style_radius(card,14,0);
    card_text=lv_label_create(card);lv_obj_set_width(card_text,322);lv_label_set_long_mode(card_text,LV_LABEL_LONG_WRAP);
    lv_label_set_text(card_text,"Anki on your Huangshan board\n\nConnect the computer bridge to begin.");
    /* 卡片与按钮之间的提示条：等待、错误和连接提示。 */
    notice=lv_label_create(screen);lv_obj_set_pos(notice,20,300);lv_obj_set_size(notice,350,45);
    lv_label_set_long_mode(notice,LV_LABEL_LONG_WRAP);
    /* 同一操作区 y=350：开始和揭示共用一整行，答案阶段换成四个评价按钮。
     * 四档按钮宽 80px，相邻按钮左边缘间距 90px；修改间距时检查右侧边界。 */
    start=button(screen,20,350,350,48,"Start review",STUDY_START);
    reveal=button(screen,20,350,350,48,"Show answer",STUDY_REVEAL);
    for(int i=0;i<4;i++)ratings[i]=button(screen,20+i*90,350,80,48,"",10+i+1);
    /* 底部行：左侧协议/连接方式，右侧结束按钮；与上方评价区分开。 */
    end_button=button(screen,270,406,100,32,"End",STUDY_END);
    footer=lv_label_create(screen);lv_obj_set_pos(footer,20,414);lv_label_set_text(footer,"BLE or USB / v1");
    strcpy(current.state,"idle");study_ui_update();
}
void study_ui_update(void)
{
    /* 评价文案在这里改：第一行是档位名称，第二行是 Anki 给出的预计间隔。
     * 按钮创建时的空字符串会被这里覆盖。不要把四档顺序和数字含义打乱。 */
    static const char *names[]={"Again","Hard","Good","Easy"};
    static char text[STUDY_TEXT_BYTES*2+32];char label[80];int idle,question,answer,ready;
    if(!study_app_snapshot(&current))return;
    lv_label_set_text(status_label,current.connected?"Computer connected":"Computer disconnected");
    lv_label_set_text(footer,current.link==STUDY_LINK_BLE?"BLE / protocol v1":
                             current.link==STUDY_LINK_UART?"USB / protocol v1":"BLE or USB / v1");
    snprintf(label,sizeof(label),"Done: %d",current.confirmed_count);lv_label_set_text(count_label,label);
    /* 状态决定显示哪个操作区：空闲/无卡→开始，问题→揭示，答案→评价。
     * 未连接或正在等待时禁用操作；结果不明时必须先在电脑核对。 */
    idle=!strcmp(current.state,"idle")||!strcmp(current.state,"empty");
    question=!strcmp(current.state,"question");answer=!strcmp(current.state,"answer");
    ready=current.connected&&!current.busy;
    if(answer)snprintf(text,sizeof(text),"%s\n\n%s",current.question,current.answer);
    else if(question)snprintf(text,sizeof(text),"%s",current.question);
    else if(!strcmp(current.state,"empty"))snprintf(text,sizeof(text),"All done for now.\nAnki has no more cards due.");
    else if(!strcmp(current.state,"idle"))snprintf(text,sizeof(text),"Anki / text cards\n\nPress Start review when connected.");
    else snprintf(text,sizeof(text),"Review paused\n\nCheck Anki on the computer.");
    lv_label_set_text(card_text,text);
    lv_label_set_text(notice,current.message);
    if(idle)lv_obj_remove_flag(start,LV_OBJ_FLAG_HIDDEN);else lv_obj_add_flag(start,LV_OBJ_FLAG_HIDDEN);
    if(question)lv_obj_remove_flag(reveal,LV_OBJ_FLAG_HIDDEN);else lv_obj_add_flag(reveal,LV_OBJ_FLAG_HIDDEN);
    enable(start,ready&&idle);enable(reveal,ready&&question);enable(end_button,ready&&strcmp(current.state,"unknown")!=0&&!idle);
    for(int i=0;i<4;i++) {
        if(answer)lv_obj_remove_flag(ratings[i],LV_OBJ_FLAG_HIDDEN);else lv_obj_add_flag(ratings[i],LV_OBJ_FLAG_HIDDEN);
        snprintf(label,sizeof(label),"%s\n%s",names[i],current.intervals[i]);
        lv_label_set_text(lv_obj_get_child(ratings[i],0),label);
        enable(ratings[i],ready&&answer&&current.ratings[i]);
    }
}
