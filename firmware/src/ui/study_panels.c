#include "study_panels.h"
#include <stdio.h>
#include <string.h>

/* All objects and callbacks in this file belong to the LVGL thread. */
static const struct study_snapshot *view;
static lv_obj_t *city,*temperature,*condition,*range,*weather_status,*refresh,*icons[3];
static lv_obj_t *task_date,*task_summary,*task_status,*task_empty,*task_rows[5],*task_titles[5],*checks[5],*ticks[5];
static lv_obj_t *task_prev,*task_next,*task_page,*task_reload,*task_add,*editor,*input,*save,*keyboard;
static int pending,creating,create_revision;
static lv_font_t city_font;

static void visible(lv_obj_t *o,int yes)
{if(yes)lv_obj_remove_flag(o,LV_OBJ_FLAG_HIDDEN);else lv_obj_add_flag(o,LV_OBJ_FLAG_HIDDEN);}
static void enabled(lv_obj_t *o,int yes)
{if(yes)lv_obj_remove_state(o,LV_STATE_DISABLED);else lv_obj_add_state(o,LV_STATE_DISABLED);}
static lv_obj_t *box(lv_obj_t *parent,int x,int y,int w,int h,unsigned color,int radius)
{
    lv_obj_t *o=lv_obj_create(parent);lv_obj_remove_style_all(o);
    lv_obj_set_pos(o,x,y);lv_obj_set_size(o,w,h);lv_obj_set_style_radius(o,radius,0);
    lv_obj_set_style_bg_color(o,lv_color_hex(color),0);lv_obj_set_style_bg_opa(o,LV_OPA_COVER,0);
    lv_obj_remove_flag(o,LV_OBJ_FLAG_SCROLLABLE|LV_OBJ_FLAG_CLICKABLE);return o;
}
static lv_obj_t *label(lv_obj_t *p,int x,int y,int w,const char *text,unsigned color)
{
    lv_obj_t *o=lv_label_create(p);lv_obj_set_pos(o,x,y);lv_obj_set_width(o,w);
    lv_obj_set_style_text_color(o,lv_color_hex(color),0);lv_label_set_text(o,text);return o;
}
static lv_obj_t *control(lv_obj_t *p,int x,int y,int w,int h,const char *text,lv_event_cb_t cb,int action)
{
    lv_obj_t *b=lv_button_create(p);lv_obj_set_pos(b,x,y);lv_obj_set_size(b,w,h);
    lv_obj_set_style_bg_color(b,lv_color_hex(0x3567c8),0);lv_obj_set_style_radius(b,10,0);
    lv_obj_set_style_shadow_width(b,0,0);lv_obj_remove_flag(b,LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_t *l=lv_label_create(b);lv_label_set_text(l,text);lv_obj_center(l);
    lv_obj_set_style_text_color(l,lv_color_white(),0);
    lv_obj_add_event_cb(b,cb,LV_EVENT_CLICKED,(void*)(rt_ubase_t)action);return b;
}
static int ready(void){return view&&view->connected&&!view->busy&&!pending;}
static void requested(int result)
{
    if(result!=RT_EOK)return;
    pending=1;enabled(refresh,0);enabled(task_reload,0);enabled(task_add,0);enabled(save,0);
    enabled(task_prev,0);enabled(task_next,0);
    for(int i=0;i<5;i++)enabled(task_rows[i],0);
}
static void weather_click(lv_event_t *e)
{(void)e;if(ready()){requested(study_app_post(STUDY_WEATHER,0,view->revision));lv_label_set_text(weather_status,"Updating...");}}
static void task_click(lv_event_t *e)
{
    int action=(int)(rt_ubase_t)lv_event_get_user_data(e);
    if(!ready())return;
    if(action==20){visible(editor,1);lv_obj_move_foreground(editor);return;}
    if(action>=0&&action<5&&action<view->task_count) {
        const struct study_task *t=&view->tasks[action];
        requested(study_app_post_task(STUDY_TODO_COMPLETE,!t->completed,NULL,t->id,t->version,view->revision));
    } else {
        int page=action==11?view->task_page-1:action==12?view->task_page+1:view->task_page;
        requested(study_app_post(STUDY_TODO_LIST,page,view->revision));
    }
    lv_label_set_text(task_status,"Saving / refreshing...");
}
static void edit_click(lv_event_t *e)
{
    int cancel=lv_event_get_code(e)==LV_EVENT_CANCEL||(int)(rt_ubase_t)lv_event_get_user_data(e)==1;
    if(cancel){visible(editor,0);return;}
    if(!ready()||!lv_textarea_get_text(input)[0])return;
    int result=study_app_post_task(STUDY_TODO_CREATE,0,lv_textarea_get_text(input),NULL,0,view->revision);
    if(result==RT_EOK){creating=1;create_revision=view->task_revision;requested(result);lv_label_set_text(task_status,"Saving task...");}
}
static void credit_click(lv_event_t *e)
{
    lv_obj_t *panel=lv_event_get_user_data(e);
    visible(panel,lv_obj_has_flag(panel,LV_OBJ_FLAG_HIDDEN));
}
static void make_icons(lv_obj_t *hero)
{
    for(int i=0;i<3;i++){
        icons[i]=box(hero,224,25,82,84,0xffffff,0);
        lv_obj_set_style_bg_opa(icons[i],LV_OPA_TRANSP,0);
    }
    box(icons[0],20,14,44,44,0xf4ba56,LV_RADIUS_CIRCLE);
    box(icons[0],38,1,7,8,0xf4ba56,4);box(icons[0],38,63,7,8,0xf4ba56,4);
    box(icons[0],5,32,8,7,0xf4ba56,4);box(icons[0],70,32,8,7,0xf4ba56,4);
    for(int i=1;i<3;i++){
        box(icons[i],10,24,34,34,0x9db5d3,LV_RADIUS_CIRCLE);
        box(icons[i],30,12,40,40,0x9db5d3,LV_RADIUS_CIRCLE);
        box(icons[i],12,38,62,23,0x9db5d3,12);
    }
    for(int i=0;i<3;i++)box(icons[2],20+i*18,66,4,12,0x5289cf,2);
}
void study_panels_init(lv_obj_t *weather,lv_obj_t *todo,const lv_font_t *font,lv_event_cb_t back)
{
    lv_obj_set_style_text_font(weather,font,0);lv_obj_set_style_text_font(todo,font,0);
    lv_obj_set_style_bg_color(weather,lv_color_hex(0xeff4fa),0);
    lv_obj_set_style_bg_grad_color(weather,lv_color_hex(0xfafcff),0);lv_obj_set_style_bg_grad_dir(weather,LV_GRAD_DIR_VER,0);
    control(weather,32,30,64,30,"Back",back,101);
    label(weather,116,37,220,"WEATHER",0x748299);
    city_font=lv_font_montserrat_24;city_font.fallback=font;
    city=label(weather,36,86,310,"Weather",0x23324a);lv_obj_set_style_text_font(city,&city_font,0);
    lv_obj_t *hero=box(weather,32,128,326,184,0xffffff,20);
    lv_obj_set_style_shadow_width(hero,18,0);lv_obj_set_style_shadow_opa(hero,12,0);
    lv_obj_set_style_shadow_color(hero,lv_color_hex(0x536b90),0);
    temperature=label(hero,22,24,200,"--°",0x25364d);lv_obj_set_style_text_font(temperature,&lv_font_montserrat_48,0);
    condition=label(hero,24,102,276,"Not loaded",0x64748b);
    range=label(hero,24,140,276,"H --°  /  L --°",0x64748b);
    make_icons(hero);
    weather_status=label(weather,32,327,326,"Connect the Mac bridge",0x79879b);
    lv_obj_set_style_text_align(weather_status,LV_TEXT_ALIGN_CENTER,0);lv_obj_set_height(weather_status,38);
    refresh=control(weather,32,372,326,40,"Refresh weather",weather_click,0);
    lv_obj_t *credit=label(weather,40,423,310,"open-meteo.com · CC BY 4.0",0x7c8aa0);
    lv_obj_set_style_text_align(credit,LV_TEXT_ALIGN_CENTER,0);lv_obj_add_flag(credit,LV_OBJ_FLAG_CLICKABLE);
    lv_obj_t *source=box(weather,32,128,326,184,0xffffff,20);
    label(source,18,24,290,"Weather data: open-meteo.com\nSummarized for this display.\nCC BY 4.0\ncreativecommons.org/\nlicenses/by/4.0/\n\nTap source below to close.",0x53657f);
    visible(source,0);lv_obj_add_event_cb(credit,credit_click,LV_EVENT_CLICKED,source);

    lv_obj_set_style_bg_color(todo,lv_color_hex(0xf4f7fc),0);
    control(todo,32,24,64,28,"Back",back,101);
    task_reload=control(todo,274,24,84,28,"Reload",task_click,10);
    lv_obj_t *title=label(todo,32,68,270,"My Day",0x3266bf);lv_obj_set_style_text_font(title,&lv_font_montserrat_24,0);
    task_date=label(todo,32,100,326,"Your personal task list",0x7c89a0);
    task_summary=label(todo,32,124,326,"Mac / local tasks",0x7c89a0);
    lv_obj_t *list=box(todo,24,152,342,180,0xf4f7fc,0);
    lv_obj_add_flag(list,LV_OBJ_FLAG_SCROLLABLE);lv_obj_set_scroll_dir(list,LV_DIR_VER);
    for(int i=0;i<5;i++){
        task_rows[i]=control(list,0,i*56,342,50,"",task_click,i);
        lv_obj_set_style_bg_color(task_rows[i],lv_color_white(),0);lv_obj_set_style_pad_all(task_rows[i],0,0);
        checks[i]=box(task_rows[i],14,15,20,20,0xffffff,LV_RADIUS_CIRCLE);
        lv_obj_set_style_border_width(checks[i],2,0);lv_obj_set_style_border_color(checks[i],lv_color_hex(0x8098ba),0);
        static const lv_point_precise_t check_points[]={{0,5},{4,9},{11,0}};
        ticks[i]=lv_line_create(checks[i]);lv_obj_set_pos(ticks[i],3,4);
        lv_line_set_points(ticks[i],check_points,3);lv_obj_set_style_line_width(ticks[i],2,0);
        lv_obj_set_style_line_color(ticks[i],lv_color_white(),0);visible(ticks[i],0);
        task_titles[i]=label(task_rows[i],48,7,278,"",0x273852);lv_obj_set_height(task_titles[i],38);
        lv_label_set_long_mode(task_titles[i],LV_LABEL_LONG_DOT);
        visible(task_rows[i],0);
    }
    task_empty=label(list,20,36,302,"A fresh start.\nAdd your first task below.",0x8c99ad);
    lv_obj_set_style_text_align(task_empty,LV_TEXT_ALIGN_CENTER,0);
    task_status=label(todo,32,337,326,"Connect the Mac bridge",0x7b8aa2);lv_obj_set_height(task_status,36);
    task_prev=control(todo,24,376,42,36,"<",task_click,11);
    task_next=control(todo,324,376,42,36,">",task_click,12);
    task_add=control(todo,76,376,238,36,"+  Add a task",task_click,20);
    task_page=label(todo,130,420,130,"",0x8492a8);lv_obj_set_style_text_align(task_page,LV_TEXT_ALIGN_CENTER,0);
    editor=box(todo,16,70,358,344,0xffffff,16);
    label(editor,16,12,326,"Add a task",0x3266bf);
    input=lv_textarea_create(editor);lv_obj_set_pos(input,16,44);lv_obj_set_size(input,326,44);
    lv_textarea_set_one_line(input,1);lv_textarea_set_max_length(input,80);lv_textarea_set_placeholder_text(input,"Task title");
    lv_obj_set_style_text_color(input,lv_color_hex(0x273852),0);
    keyboard=lv_keyboard_create(editor);lv_obj_set_pos(keyboard,16,102);lv_obj_set_size(keyboard,326,176);
    lv_keyboard_set_textarea(keyboard,input);lv_obj_add_event_cb(keyboard,edit_click,LV_EVENT_READY,NULL);
    lv_obj_add_event_cb(keyboard,edit_click,LV_EVENT_CANCEL,NULL);
    save=control(editor,16,292,210,38,"Add task",edit_click,0);
    control(editor,238,292,104,38,"Cancel",edit_click,1);visible(editor,0);
}
void study_panels_update(const struct study_snapshot *snapshot)
{
    view=snapshot;if(!view->busy)pending=0;
    int can=ready();char text[128];
    if(view->weather_ready){
        lv_label_set_text(city,view->weather_city);snprintf(text,sizeof(text),"%s°",view->weather_temperature);
        lv_label_set_text(temperature,text);lv_label_set_text(condition,view->weather_condition);
        lv_label_set_text(range,view->weather_range);
        snprintf(text,sizeof(text),"Updated %s · %s",view->weather_updated,
                 !view->connected?"Disconnected / cached":view->weather_offline?"Offline / cached":view->weather_cached?"Cached":"Live");
        lv_label_set_text(weather_status,text);
    } else lv_label_set_text(weather_status,view->weather_text[0]?view->weather_text:"Connect the Mac bridge");
    int icon=view->weather_icon==0?0:view->weather_icon==2||view->weather_icon==4?2:1;
    for(int i=0;i<3;i++)visible(icons[i],view->weather_ready&&i==icon);
    enabled(refresh,can);
    lv_label_set_text(lv_obj_get_child(refresh,0),view->busy?"Please wait...":"Refresh weather");
    lv_label_set_text(task_date,view->task_date[0]?view->task_date:"Your personal task list");
    snprintf(text,sizeof(text),"%d remaining · %d completed",view->task_total-view->task_completed,view->task_completed);
    lv_label_set_text(task_summary,text);
    lv_label_set_text(task_status,view->task_message[0]?view->task_message:!view->connected?"Offline · saved on Mac":view->busy?"Working...":"Mac / local tasks");
    visible(task_empty,view->task_count==0);
    for(int i=0;i<5;i++){
        visible(task_rows[i],i<view->task_count);enabled(task_rows[i],can);
        if(i>=view->task_count)continue;
        const struct study_task *t=&view->tasks[i];lv_label_set_text(task_titles[i],t->title);
        lv_obj_set_style_text_color(task_titles[i],lv_color_hex(t->completed?0x96a1b1:0x273852),0);
        lv_obj_set_style_text_decor(task_titles[i],t->completed?LV_TEXT_DECOR_STRIKETHROUGH:LV_TEXT_DECOR_NONE,0);
        lv_obj_set_style_bg_color(checks[i],lv_color_hex(t->completed?0x3567c8:0xffffff),0);visible(ticks[i],t->completed);
    }
    enabled(task_reload,can);enabled(task_add,can);enabled(save,can);
    enabled(task_prev,can&&view->task_page>0);enabled(task_next,can&&view->task_page+1<view->task_pages);
    snprintf(text,sizeof(text),"%d / %d",view->task_page+1,view->task_pages?view->task_pages:1);lv_label_set_text(task_page,text);
    if(creating&&!view->busy){
        if(view->task_revision>create_revision){lv_textarea_set_text(input,"");visible(editor,0);}
        creating=0;
    }
}
