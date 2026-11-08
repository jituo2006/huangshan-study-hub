#include "study_model.h"
#include "lvgl.h"
#include <string.h>
#include <stdio.h>

static lv_obj_t *status_label,*count_label,*card_text,*notice,*start,*reveal,*end_button,*ratings[4];
static struct study_snapshot current;
static void clicked(lv_event_t *e)
{
    int value=(int)(rt_ubase_t)lv_event_get_user_data(e);
    if(current.busy||!current.connected)return;
    if(study_app_post(value>=10?STUDY_GRADE:value,value>=10?value-10:0)==RT_EOK) {
        current.busy=1;
        lv_obj_add_state(start,LV_STATE_DISABLED);lv_obj_add_state(reveal,LV_STATE_DISABLED);
        lv_obj_add_state(end_button,LV_STATE_DISABLED);
        for(int i=0;i<4;i++)lv_obj_add_state(ratings[i],LV_STATE_DISABLED);
        lv_label_set_text(notice,"Waiting for Anki confirmation...");
    }
}
static lv_obj_t *button(lv_obj_t *parent,int x,int y,int w,int h,const char *text,int action)
{
    lv_obj_t *b=lv_button_create(parent);lv_obj_set_pos(b,x,y);lv_obj_set_size(b,w,h);
    lv_obj_set_style_radius(b,12,0);lv_obj_set_style_bg_color(b,lv_color_hex(0x1f6558),0);
    lv_obj_t *l=lv_label_create(b);lv_label_set_text(l,text);lv_obj_center(l);
    lv_obj_add_event_cb(b,clicked,LV_EVENT_CLICKED,(void*)(rt_ubase_t)action);return b;
}
static void enable(lv_obj_t *b,int yes)
{if(yes)lv_obj_remove_state(b,LV_STATE_DISABLED);else lv_obj_add_state(b,LV_STATE_DISABLED);}
void study_ui_init(void)
{
    lv_obj_t *screen=lv_screen_active();
    lv_obj_set_style_bg_color(screen,lv_color_hex(0x10221f),0);
    lv_obj_set_style_text_color(screen,lv_color_hex(0xe7f4ee),0);
    lv_obj_set_style_text_font(screen,&lv_font_source_han_sans_sc_16_cjk,0);
    lv_obj_remove_flag(screen,LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_t *title=lv_label_create(screen);lv_label_set_text(title,"StudyHub / ANKI");lv_obj_set_pos(title,20,16);
    lv_obj_set_style_text_font(title,&lv_font_montserrat_24,0);
    status_label=lv_label_create(screen);lv_obj_set_pos(status_label,20,50);
    count_label=lv_label_create(screen);lv_obj_set_pos(count_label,270,50);
    lv_obj_t *card=lv_obj_create(screen);lv_obj_set_pos(card,16,78);lv_obj_set_size(card,358,216);
    lv_obj_set_style_bg_color(card,lv_color_hex(0xf1f3e8),0);lv_obj_set_style_text_color(card,lv_color_hex(0x142c25),0);
    lv_obj_set_style_border_width(card,0,0);lv_obj_set_style_radius(card,14,0);
    card_text=lv_label_create(card);lv_obj_set_width(card_text,322);lv_label_set_long_mode(card_text,LV_LABEL_LONG_WRAP);
    lv_label_set_text(card_text,"Anki on your Huangshan board\n\nConnect the computer bridge to begin.");
    notice=lv_label_create(screen);lv_obj_set_pos(notice,20,300);lv_obj_set_size(notice,350,45);
    lv_label_set_long_mode(notice,LV_LABEL_LONG_WRAP);
    start=button(screen,20,350,350,48,"Start review",STUDY_START);
    reveal=button(screen,20,350,350,48,"Show answer",STUDY_REVEAL);
    for(int i=0;i<4;i++)ratings[i]=button(screen,20+i*90,350,80,48,"",10+i+1);
    end_button=button(screen,270,406,100,32,"End",STUDY_END);
    lv_obj_t *footer=lv_label_create(screen);lv_obj_set_pos(footer,20,414);lv_label_set_text(footer,"USB / protocol v1");
    strcpy(current.state,"idle");study_ui_update();
}
void study_ui_update(void)
{
    static const char *names[]={"Again","Hard","Good","Easy"};
    static char text[STUDY_TEXT_BYTES*2+32];char label[80];int idle,question,answer,ready;
    if(!study_app_snapshot(&current))return;
    lv_label_set_text(status_label,current.connected?"Computer connected":"Computer disconnected");
    snprintf(label,sizeof(label),"Done: %d",current.confirmed_count);lv_label_set_text(count_label,label);
    idle=!strcmp(current.state,"idle")||!strcmp(current.state,"empty");
    question=!strcmp(current.state,"question");answer=!strcmp(current.state,"answer");
    ready=current.connected&&!current.busy;
    if(answer)snprintf(text,sizeof(text),"%s\n\n%s",current.question,current.answer);
    else if(question)snprintf(text,sizeof(text),"%s",current.question);
    else if(!strcmp(current.state,"empty"))snprintf(text,sizeof(text),"All done for now.\nAnki has no more cards due.");
    else if(!strcmp(current.state,"idle"))snprintf(text,sizeof(text),"Anki / text cards\n\nPress Start review when connected.");
    else snprintf(text,sizeof(text),"Review paused\n\nCheck Anki on the computer.");
    lv_label_set_text(card_text,text);
    lv_label_set_text(notice,current.busy?"Waiting for Anki confirmation...":current.message);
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
