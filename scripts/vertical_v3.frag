#version 330
// Coordinates throughout the pipeline are top-down print pixels (including readback).
out vec4 frag;
uniform sampler2D art, grain, typePage, lettering;
uniform int layoutKind;
uniform float timeIn, span, countGlyph, cursor, lyricAlpha, lift, phase, printAlpha, pulse, voicing;
uniform vec2 focus, drift;
uniform vec3 paper, ink, quiet, accent;
const vec2 size = vec2(1080,1920);
const vec4 lyricBox = vec4(84,1153,910,332);
const float pi = 3.14159265;
float stroke(float d,float w){return 1.-smoothstep(w,w+1.05,abs(d));}
void main(){
    vec2 p=gl_FragCoord.xy, uv=p/size;
    float t=clamp(timeIn/10.,0.,1.);
    float a=.5-.5*cos(pi*t);
    float n=texture(grain,p/512.).r-.5;
    float fibres=texture(grain,(p+vec2(31,99))/vec2(1470.,915.)).r-.5;
    float shade=.015*(.35-uv.y)+.006*sin(uv.x*3.+uv.y*1.6);
    vec3 col=paper+vec3(shade + n*.043 + fibres*.026);
    bool book=(layoutKind==0 || layoutKind==5);
    bool disc=(layoutKind==3 || layoutKind==4);
    vec4 box=(book ? vec4(0,0,1080,1250) : layoutKind==1 ? vec4(84,228,912,654) :
              layoutKind==2 ? vec4(254,220,826,690) : layoutKind==4 ? vec4(232,226,684,684) : vec4(217,232,666,666));
    vec2 mid=box.xy+box.zw*.5;
    float rad=box.w*.5;
    if(disc){
        vec2 d=p-mid;
        float normR=length(d);
        float rim=stroke(normR-rad-16.,.45);
        col=mix(col,accent,(.43+.15*pulse)*rim);
        // A copperplate orbit sits behind the circular crop, not on top of the portrait.
        float an=(layoutKind==4 ? -.38 : -.29);
        vec2 q=mat2(cos(an),-sin(an),sin(an),cos(an))*d;
        vec2 rr=(layoutKind==4 ? vec2(476,181) : vec2(466,195));
        float e=(length(q/rr)-1.)*rr.y;
        col=mix(col,accent,.50*stroke(e,.40));
        float angle=phase + .46*a;
        vec2 node=mid+vec2((rad+16.)*cos(angle),(rad+16.)*sin(angle));
        col=mix(col,accent,1.-smoothstep(3.+pulse,4.+pulse,length(p-node)));
    }
    vec2 pos=(p-box.xy)/box.zw;
    vec2 edge=min(pos,1.-pos)*box.zw;
    float mask=disc ? 1.-smoothstep(rad-.65,rad+.65,length(p-mid)) : smoothstep(-.55,.55,min(edge.x,edge.y));
    if(mask>0.){
        vec2 fit=vec2(min(1.,box.z/box.w),min(1.,box.w/box.z));
        float travel=layoutKind==5 ? (1.-a) : a;
        vec2 extent=fit*span*(1.-.062*travel);
        vec2 cent=clamp(focus+drift*(a-.5),extent*.5+.001,1.-extent*.5-.001);
        vec3 paint=texture(art,cent+(pos-.5)*extent).rgb;
        paint=clamp((paint-.42)*1.045+.42,0.,1.);
        paint=mix(paint,paint*(.84+.22*paper),.19);
        // The recording only breathes through the warm pigment. Text and paper stay still.
        float gold=smoothstep(.12,.46,paint.r-paint.b)*smoothstep(.22,.72,dot(paint,vec3(.213,.715,.072)));
        paint+=gold*pulse*vec3(.037,.024,.005);
        if(book){
            float topLight=smoothstep(0.,260.,p.y);
            paint*=mix(.54,1.,topLight);
            float bottom=smoothstep(layoutKind==5?775.:822.,1247.,p.y);
            paint=mix(paint,col,bottom);
        }
        col=mix(col,paint,mask);
    }
    vec4 printed=texture(typePage,uv);
    float reveal=printAlpha;
    if((layoutKind==0 || layoutKind==4 || layoutKind==5) && p.y>1115. && p.y<1600.){
        float delay=(p.y<1297. ? .09 : p.y<1480. ? .29 : .52)+.13*uv.x;
        reveal*=smoothstep(delay,delay+.48,timeIn);
    }
    col=mix(col,printed.rgb,printed.a*reveal);
    vec2 lp=(p-lyricBox.xy-vec2(0.,lift))/lyricBox.zw;
    if(countGlyph>0. && all(greaterThanEqual(lp,vec2(0))) && all(lessThan(lp,vec2(1)))){
        vec2 letter=texture(lettering,lp).rg;
        // The whole line is legible before the note; a narrow band of ink follows the YRC.
        float delta=cursor-letter.g*countGlyph;
        float read=smoothstep(-.14,.27,delta);
        float glint=(1.-smoothstep(.10,1.05,abs(delta-.06)))*.94;
        vec3 color=mix(mix(quiet,ink,.24),ink,read);
        color=mix(color,accent,glint*voicing);
        col=mix(col,color,letter.r*lyricAlpha);
    }
    if(layoutKind==5) col=mix(col,vec3(.047,.051,.057),smoothstep(9.05,9.98,timeIn)*.96);
    frag=vec4(col,1.);
}
