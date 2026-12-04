// Render V5.4.1 P1 from the approved V5.3 sampler. Node.js, ffmpeg with libass and ffprobe.
// Usage: node spectrum.cjs PROJECT EMPTY_WORK_DIR [--cpu]. Never overwrites an output.
const fs=require('node:fs'), path=require('node:path'), cp=require('node:child_process');
const root=path.resolve(process.argv[2]), work=path.resolve(process.argv[3]);
const name='P1-愿终聚向远方-v5.4.1-紧凑百柱频谱试听-120s.mp4';
const source=path.join(root,'output','v5.3','P1-愿终聚向远方-v5.3-纯试听-120s.mp4');
const colors=JSON.parse(fs.readFileSync(path.join(root,'scripts','preview_vertical_config.json'),'utf8')).cuts.map(c=>c.color.map((v,i)=>.53*v+.47*[239,224,202][i]));
const run=(bin,args,o={})=>cp.execFileSync(bin,args,{cwd:work,maxBuffer:128*1024*1024,windowsHide:true,...o});
if(fs.existsSync(path.join(work,name)) || fs.existsSync(path.join(work,'bars.ass')))throw Error('Work files already exist');
const rate=48000,fps=60,frames=7200,bands=100,lo=16,hi=23500;
const buf=run('ffmpeg',['-v','error','-i',source,'-map','0:a:0','-t','120','-ac','2','-ar','48000','-f','f32le','pipe:1']);
const pcm=new Float32Array(buf.buffer,buf.byteOffset,buf.byteLength/4); if(pcm.length!==2*rate*120) throw Error('Unexpected audio length: '+pcm.length);
const edges=Array.from({length:bands+1},(_,j)=>lo*(hi/lo)**(j/bands));
// Two real signals packed into one complex FFT. Pair energies, not L+R: anti-phase stereo remains visible.
function analyzer(n,which){const re=new Float64Array(n),im=new Float64Array(n),win=new Float64Array(n),rev=new Uint16Array(n),cs=new Float64Array(n/2),sn=new Float64Array(n/2),spec=new Float64Array(n/2);
 const bits=Math.log2(n); for(let k=0;k<n;k++){win[k]=.5-.5*Math.cos(2*Math.PI*k/n);rev[k]=(rev[k>>1]>>1)|((k&1)<<(bits-1));if(k<n/2){cs[k]=Math.cos(2*Math.PI*k/n);sn[k]=-Math.sin(2*Math.PI*k/n);}}
 const buckets=[];for(let j=0;j<bands;j++){if(!which(Math.sqrt(edges[j]*edges[j+1])))continue;const a=edges[j]*n/rate,b=edges[j+1]*n/rate,weights=[];for(let k=Math.max(1,Math.floor(a));k<=Math.ceil(b);k++){let w=Math.min(b,k+.5)-Math.max(a,k-.5);if(w>0)weights.push([k,w]);}buckets.push([j,weights]);}
 return (center,arr,offset)=>{for(let k=0;k<n;k++){const i=(center+k-n/2)*2,r=rev[k];re[r]=i>=0&&i<pcm.length?pcm[i]*win[k]:0;im[r]=i>=0&&i<pcm.length?pcm[i+1]*win[k]:0;}
 for(let m=2;m<=n;m*=2){const h=m/2,step=n/m;for(let p=0;p<n;p+=m){for(let j=0;j<h;j++){const a=p+j,b=a+h,t=j*step,x=cs[t]*re[b]-sn[t]*im[b],y=sn[t]*re[b]+cs[t]*im[b];re[b]=re[a]-x;im[b]=im[a]-y;re[a]+=x;im[a]+=y;}}}
 for(const [j,ws] of buckets){let e=0;for(const [k,w] of ws){const t=n-k;e+=w*(re[k]**2+im[k]**2+re[t]**2+im[t]**2);}arr[offset+j]=10*Math.log10(1e-14+e/(.75*n*n));}}
}
const banks=[analyzer(32768,f=>f<96),analyzer(8192,f=>f>=96&&f<420),analyzer(4096,f=>f>=420&&f<1800),analyzer(1024,f=>f>=1800)];
const db=new Float32Array(frames*bands);for(let f=0;f<frames;f++)for(const a of banks)a(Math.round((f+.5)*rate/fps),db,f*bands);
const sorted=x=>x.sort((a,b)=>a-b),clamp=x=>Math.max(0,Math.min(1,x));
// One calibration for the whole record, never normalize individual songs or frames.
const ceiling=edges.slice(0,-1).map((_,j)=>{const a=[];for(let f=0;f<frames;f+=6)a.push(db[f*bands+j]);return Math.max(-33,Math.min(-9,a[Math.floor(sorted(a).length*.94)]));});
const ts=f=>{let t=Math.round(100*f/fps);return `0:${String(Math.floor(t/6000)).padStart(2,'0')}:${String(Math.floor(t/100)%60).padStart(2,'0')}.${String(t%100).padStart(2,'0')}`;};
let lines=['[Script Info]','ScriptType: v4.00+','PlayResX: 1080','PlayResY: 1920','ScaledBorderAndShadow: yes','YCbCr Matrix: TV.709','[V4+ Styles]','Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding','Style: Bars,Arial,20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1','[Events]','Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text'];
const smooth=new Float64Array(bands),stats=Array.from({length:12},()=>({max:0,sum:0}));
for(let f=0;f<frames;f++){const t=f/fps,i=Math.min(11,Math.floor(t/10)),e=Math.round(t/10),dt=t-10*e;let rgb=colors[i];if(e>0&&e<12&&Math.abs(dt)<.4){let u=clamp((dt+.4)/.8);u=u*u*(3-2*u);rgb=colors[e-1].map((c,j)=>c*(1-u)+colors[e][j]*u);}
 const hex=rgb.map(v=>Math.round(v).toString(16).padStart(2,'0')).reverse().join('');let bars=[];
 for(let j=0;j<bands;j++){const v=clamp((db[f*bands+j]-ceiling[j]+41)/44)**1.48;smooth[j]+=(v-smooth[j])*(v>smooth[j]?.76:.24);const h=Math.round(55*smooth[j]);stats[i].max=Math.max(stats[i].max,h);stats[i].sum+=h;if(h<1)continue;const x=j*6;bars.push(`m ${x} ${55-h} l ${x+5} ${55-h} ${x+5} 55 ${x} 55`);}
 if(bars.length)lines.push(`Dialogue: 0,${ts(f)},${ts(f+1)},Bars,,0,0,0,,{\\an7\\pos(248,1093)\\bord0\\shad0\\1c&H${hex}&\\alpha&H18&\\p1}${bars.join(' ')}`);}
fs.writeFileSync(path.join(work,'bars.ass'),lines.join('\n'));console.log('Bar heights by track [max,mean] px:',stats.map(s=>[s.max,+(s.sum/(600*bands)).toFixed(1)]));
const enc=process.argv.includes('--cpu')?['-c:v','libx264','-crf','16','-preset','fast']:['-c:v','h264_nvenc','-preset','p5','-tune','hq','-rc','vbr','-cq','17','-b:v','0'];
run('ffmpeg',['-hide_banner','-nostats','-loglevel','warning','-n','-i',source,'-map','0:v:0','-map','0:a:0','-map_chapters','0','-vf','swaprect=w=32:h=40:x1=192:y1=1116:x2=158:y2=1116,swaprect=w=16:h=40:x1=264:y1=1116:x2=190:y2=1116,swaprect=w=32:h=40:x1=318:y1=1116:x2=204:y2=1116,ass=bars.ass',...enc,'-pix_fmt','yuv420p','-colorspace','bt709','-color_range','tv','-c:a','copy','-metadata','title=愿终聚向远方 · V5.4.1 紧凑百柱频谱试听','-movflags','+faststart',name],{stdio:'inherit'});
