#include "study_protocol.h"
#include <string.h>
#include <math.h>

static int identifier(const cJSON *v, int upper)
{
    size_t i, n;
    if (!cJSON_IsString(v) || !v->valuestring) return 0;
    n = strlen(v->valuestring);
    if (!n || n > (upper ? 64 : 96)) return 0;
    for (i = 0; i < n; ++i) {
        unsigned char c = v->valuestring[i];
        if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_') continue;
        if (!upper && ((c >= 'a' && c <= 'z') || c == '.' || c == ':' || c == '-')) continue;
        return 0;
    }
    return 1;
}
static int equals(const cJSON *v, const char *s)
{ return cJSON_IsString(v) && strcmp(v->valuestring, s) == 0; }
static int oneof(const char *s, const char *const *names, size_t n)
{ size_t i; if (!s) return 0; for (i=0;i<n;++i) if (!strcmp(s,names[i])) return 1; return 0; }
static int unique_tree(const cJSON *v, unsigned depth, unsigned max_depth)
{
    const cJSON *a, *b;
    if (depth > max_depth || (cJSON_IsNumber(v) && !isfinite(v->valuedouble))) return 0;
    for (a=v->child;a;a=a->next) {
        if (cJSON_IsObject(v)) for (b=a->next;b;b=b->next)
            if (a->string && b->string && !strcmp(a->string,b->string)) return 0;
        if (!unique_tree(a,depth+1,max_depth)) return 0;
    }
    return 1;
}
int study_envelope_valid(const cJSON *r)
{
    static const char *const fields[]={"v","type","session","op","payload","request_id","operation_id","status","error"};
    static const char *const ops[]={"system.hello","system.ping","system.status","anki.start","anki.reveal","anki.grade","anki.end","anki.extra","todo.list","todo.create","todo.complete","weather.get","operation.get"};
    const cJSON *v, *type, *op, *p, *e, *a;
    if (!cJSON_IsObject(r) || !unique_tree(r,0,18)) return 0;
    for(a=r->child;a;a=a->next) if(!oneof(a->string,fields,9)) return 0;
    v=cJSON_GetObjectItemCaseSensitive(r,"v");
    type=cJSON_GetObjectItemCaseSensitive(r,"type");op=cJSON_GetObjectItemCaseSensitive(r,"op");
    p=cJSON_GetObjectItemCaseSensitive(r,"payload");
    if (!cJSON_IsNumber(v) || v->valuedouble != 1 || !cJSON_IsObject(p) || !unique_tree(p,0,16) ||
        !identifier(cJSON_GetObjectItemCaseSensitive(r,"session"),0) || !cJSON_IsString(op)) return 0;
    if (equals(type,"event")) {
        if (!equals(op,"snapshot.updated") && !equals(op,"system.log")) return 0;
        return !cJSON_HasObjectItem(r,"request_id") && !cJSON_HasObjectItem(r,"operation_id") &&
               !cJSON_HasObjectItem(r,"status") && !cJSON_HasObjectItem(r,"error");
    }
    if ((!equals(type,"request") && !equals(type,"response")) || !oneof(op->valuestring,ops,13) ||
        !identifier(cJSON_GetObjectItemCaseSensitive(r,"request_id"),0)) return 0;
    a=cJSON_GetObjectItemCaseSensitive(r,"operation_id");
    if ((a || equals(op,"anki.grade") || equals(op,"anki.extra") || equals(op,"todo.create") || equals(op,"todo.complete") || equals(op,"operation.get")) && !identifier(a,0)) return 0;
    if (equals(type,"request")) return !cJSON_HasObjectItem(r,"status") && !cJSON_HasObjectItem(r,"error");
    v=cJSON_GetObjectItemCaseSensitive(r,"status");e=cJSON_GetObjectItemCaseSensitive(r,"error");
    if (!equals(v,"ok") && !equals(v,"error") && !equals(v,"unknown")) return 0;
    if ((equals(v,"ok") && e) || (equals(v,"error") && !e)) return 0;
    if (e) {
        a=cJSON_GetObjectItemCaseSensitive(e,"message");
        if (!cJSON_IsObject(e) || cJSON_GetArraySize(e)!=2 || !identifier(cJSON_GetObjectItemCaseSensitive(e,"code"),1) ||
            !cJSON_IsString(a) || !strlen(a->valuestring) || strlen(a->valuestring)>1024) return 0;
        size_t chars=0;const unsigned char *s=(const unsigned char*)a->valuestring;
        for(;*s;s++)if((*s&0xc0)!=0x80)chars++;
        if(chars>256)return 0;
    }
    return 1;
}
static int text_valid(const unsigned char *s, size_t n)
{
    size_t i=0; unsigned int c,k,min;
    while (i<n) {
        c=s[i++];
        if (c<128) { if (!c) return 0; continue; }
        if (c>=0xc2 && c<=0xdf) {k=1;min=0x80;c&=31;}
        else if(c>=0xe0 && c<=0xef) {k=2;min=0x800;c&=15;}
        else if(c>=0xf0 && c<=0xf4) {k=3;min=0x10000;c&=7;}
        else return 0;
        while(k--) {if(i>=n || (s[i]&0xc0)!=0x80) return 0;c=(c<<6)|(s[i++]&63);}
        if(c<min || c>0x10ffff || (c>=0xd800 && c<=0xdfff)) return 0;
    }
    return 1;
}
void study_decoder_expire(struct study_decoder *d, unsigned int now)
{
    if(d->size && (unsigned int)(now-d->started_ms)>=3000) {
        d->size=0;d->dropping=1;d->rejected++;
    }
}
cJSON *study_decoder_feed(struct study_decoder *d, unsigned char c, unsigned int now)
{
    cJSON *r;const char *end;size_t i,key_start=0;int depth=0,quoted=0,escape=0;
    study_decoder_expire(d,now);
    if(d->dropping) {if(c=='\n') d->dropping=0;return NULL;}
    if(c!='\n') {
        if(d->size>=STUDY_FRAME_BYTES-1) {d->size=0;d->dropping=1;d->rejected++;return NULL;}
        if(!d->size)d->started_ms=now;
        d->data[d->size++]=(char)c;return NULL;
    }
    if(!d->size)return NULL;
    d->data[d->size]=0;
    if(!text_valid((unsigned char*)d->data,d->size))goto bad;
    /* Bound nesting before cJSON recursion, ignoring braces inside strings. */
    for(i=0;i<d->size;i++) {
        char t=d->data[i];
        if(quoted) {
            /* cJSON stores C strings: reject embedded NUL instead of silently
             * truncating an identifier or card. This device subset is explicit. */
            if(escape) {if(t=='u' && i+4<d->size && !strncmp(d->data+i+1,"0000",4))goto bad;escape=0;}
            else if(t=='\\')escape=1;
            else if(t=='"') {
                quoted=0;
                if(depth==1) {
                    size_t j=i+1;while(j<d->size && (d->data[j]==' '||d->data[j]=='\t'||d->data[j]=='\r'))j++;
                    if(j<d->size && d->data[j]==':') {
                        cJSON *key=cJSON_ParseWithLengthOpts(d->data+key_start,i-key_start+1,NULL,0);
                        int version=equals(key,"v");cJSON_Delete(key);
                        if(version) {
                            j++;while(j<d->size && (d->data[j]==' '||d->data[j]=='\t'||d->data[j]=='\r'))j++;
                            if(j>=d->size||d->data[j++]!='1')goto bad;
                            if(j<d->size && d->data[j]!=','&&d->data[j]!='}'&&d->data[j]!=' '&&d->data[j]!='\t'&&d->data[j]!='\r')goto bad;
                        }
                    }
                }
            }
        }
        else if(t=='"') {quoted=1;key_start=i;}
        else if(t=='{' || t=='[') {if(++depth>18)goto bad;}
        else if(t=='}' || t==']')depth--;
    }
    r=cJSON_ParseWithLengthOpts(d->data,d->size+1,&end,1);
    d->size=0;
    if(r && study_envelope_valid(r))return r;
    cJSON_Delete(r);
bad:
    d->size=0;d->rejected++;return NULL;
}
