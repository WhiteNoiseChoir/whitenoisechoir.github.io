/* WNC local browser upscaler, independent of audio Studio. No upload. */
const $=id=>document.getElementById(id);
const limit=100*1024*1024;
let file=null,busy=false,job=0,engine=null,originalURL=null,resultURL=null,reportURL=null;
const names=['source','method','quality','start'];
const status=(p,m)=>{$('progress').value=p;$('status').textContent=m;};
function clearOutput(){
 for(const u of [resultURL,reportURL])if(u)URL.revokeObjectURL(u);
 resultURL=reportURL=null;$('result').removeAttribute('src');$('result').load();$('downloads').replaceChildren();$('qa').hidden=true;$('qa').textContent='';
}
function setBusy(v){busy=v;for(const id of names)$(id).disabled=v||(id==='start'&&!file);$('cancel').disabled=!v;}
function selectFile(f){
 if(busy)return;
 clearOutput();if(originalURL)URL.revokeObjectURL(originalURL);originalURL=null;file=null;
 $('original').removeAttribute('src');$('original').load();
 if(!f){$('source-info').textContent='Chưa chọn clip.';setBusy(false);return;}
 if(!/\.mp4$/i.test(f.name)||f.size>limit||f.size===0){$('source-info').textContent='Chỉ nhận MP4 tối đa 100 MB, không rỗng.';setBusy(false);return;}
 file=f;originalURL=URL.createObjectURL(f);$('original').src=originalURL;
 $('source-info').textContent=f.name+' · '+(f.size/1048576).toFixed(1)+' MB · sẽ kiểm định trước khi xử lý.';status(0,'Sẵn sàng.');setBusy(false);
}
$('source').addEventListener('change',()=>selectFile($('source').files[0]));
$('drop').addEventListener('dragover',e=>{e.preventDefault();if(!busy)$('drop').classList.add('over');});
$('drop').addEventListener('dragleave',()=>$('drop').classList.remove('over'));
$('drop').addEventListener('drop',e=>{e.preventDefault();$('drop').classList.remove('over');if(!busy)selectFile(e.dataTransfer.files[0]);});
const video=p=>p.streams.find(s=>s.codec_type==='video'&&!s.disposition?.attached_pic);
const audios=p=>p.streams.filter(s=>s.codec_type==='audio');
const duration=(p,v)=>Number(v.duration||p.format?.duration);
const known=x=>x&&!['unknown','unspecified','reserved','N/A'].includes(x);
const rate=x=>{const [a,b]=String(x||'0/1').split('/').map(Number);return b?a/b:0;};
const frames=x=>Number(x.nb_read_frames);
const colorFields=[['color_primaries','-color_primaries'],['color_transfer','-color_trc'],['color_space','-colorspace'],['color_range','-color_range']];
function inputGeometry(w,h){
 if(!Number.isInteger(w)||!Number.isInteger(h)||w<=0||h<=0)throw Error('Không đọc được kích thước video nguồn.');
 const label=w+' × '+h;
 if(w>3840||h>2160)throw Error('Nguồn '+label+' vượt giới hạn UHD 3840 × 2160.');
 const delta=w*9-h*16,den=h*16,errorPct=Math.abs(delta)/den*100;
 if(Math.abs(delta)*50>den)throw Error('Nguồn '+label+' lệch tỷ lệ 16:9 '+errorPct.toFixed(2)+'%, vượt mức 2%.');
 const sw=delta>0?2*Math.ceil(h?2160*w/h/2:0):3840,sh=delta<0?2*Math.ceil(3840*h/w/2):2160;
 const x=2*Math.floor((sw-3840)/4),y=2*Math.floor((sh-2160)/4);
 return {aspect_error_pct:errorPct,scaled_width:sw,scaled_height:sh,crop_left:x,crop_top:y,crop_right:sw-3840-x,crop_bottom:sh-2160-y,mode:delta===0?'exact_16_9':'cover_center_crop'};
}
function checkInput(p){
 const v=video(p);if(!v||p.streams.filter(s=>s.codec_type==='video').length!==1)throw Error('Cần đúng một luồng video.');
 const d=duration(p,v),pix=v.pix_fmt||'';
 if(!(d>0&&d<=30))throw Error('Chỉ xử lý clip tối đa 30 giây.');
 inputGeometry(v.width,v.height);
 if(!['1:1','0:1','N/A',undefined].includes(v.sample_aspect_ratio)||v.side_data_list?.some(s=>Number(s.rotation))||Number(v.tags?.rotate||0))throw Error('Nguồn có pixel không vuông hoặc metadata xoay.');
 if(!['yuv420p','yuv422p','yuv444p','nv12'].includes(pix)||['smpte2084','arib-std-b67'].includes(v.color_transfer)||v.color_primaries==='bt2020'||v.color_range==='pc'||!['unknown','progressive',undefined].includes(v.field_order))throw Error('Chỉ hỗ trợ SDR YUV 8-bit progressive limited-range; nguồn HDR/full-range/10-bit cần pipeline riêng.');
 if(!Number.isFinite(frames(v))||frames(v)<=0||!rate(v.avg_frame_rate))throw Error('Không xác minh được khung hình nguồn.');
 return v;
}
function argsFor(p,v,method,quality){
 const g=inputGeometry(v.width,v.height);
 const filter='scale='+g.scaled_width+':'+g.scaled_height+':flags='+method+'+accurate_rnd+full_chroma_int'+(g.mode==='cover_center_crop'?',crop=3840:2160:'+g.crop_left+':'+g.crop_top:'')+',setsar=1';
 const args=['-i','/source/input.mp4','-map','0:'+v.index,'-map','0:a?','-map_metadata','-1','-map_chapters','-1','-vf',filter,'-c:v','libx264','-preset','veryfast','-crf',quality==='master'?'16':'19','-threads','1','-pix_fmt','yuv420p','-fps_mode','passthrough'];
 for(const [key,flag] of colorFields)if(known(v[key]))args.push(flag,v[key]);
 audios(p).forEach((s,i)=>{args.push('-c:a:'+i,s.codec_name==='aac'?'copy':'aac');if(s.codec_name!=='aac')args.push('-b:a:'+i,'320k');});
 return [...args,'-movflags','+faststart','output.mp4'];
}
function validate(a,b){
 const x=video(a),y=video(b),fps=rate(x.avg_frame_rate),tol=Math.max(.12,2/fps);
 const checks={uhd:y?.width===3840&&y?.height===2160,codec:y?.codec_name==='h264',frames:!!y&&frames(x)===frames(y),duration:!!y&&Math.abs(duration(a,x)-duration(b,y))<=tol,fps:!!y&&Math.abs(rate(y.avg_frame_rate)-fps)<=Math.max(.01,fps*.005),audio_streams:audios(a).length===audios(b).length&&audios(b).every(s=>s.codec_name==='aac'),color_tags:!!y&&colorFields.every(([k])=>!known(x[k])||x[k]===y[k]),square_pixels:y?.sample_aspect_ratio==='1:1'};
 if(Object.values(checks).some(v=>!v))throw Error('Kiểm định không đạt: '+Object.keys(checks).filter(k=>!checks[k]).join(', '));
 return checks;
}
// core 0.12.10 can return -1 even when ffprobe writes valid JSON (upstream #817).
// Never accept this code alone: require a fresh, complete probe document and decoded video frames.
async function probe(ff,path,out){
 const code=await ff.ffprobe(['-v','error','-count_frames','-show_error','-show_streams','-show_format','-of','json',path,'-o',out]);
 const detail='ffprobe '+path+' · mã '+code;
 if(code!==0&&code!==-1)throw Error(detail+' · không đọc được thông số.');
 let p;
 try{p=JSON.parse(await ff.readFile(out,'utf8'));}
 catch(e){throw Error(detail+' · không có JSON hợp lệ: '+(e?.message||String(e)));}
 if(!p||p.error||!Array.isArray(p.streams)||!p.format)throw Error(detail+' · metadata thiếu hoặc có lỗi.');
 const v=video(p);
 if(!v||!Number.isInteger(Number(v.nb_read_frames))||Number(v.nb_read_frames)<=0||!(duration(p,v)>0)||!rate(v.avg_frame_rate)||!(v.width>0&&v.height>0))throw Error(detail+' · thiếu thông số hoặc số frame giải mã.');
 return p;
}
function link(url,name,label){const a=document.createElement('a');a.href=url;a.download=name;a.textContent=label;$('downloads').append(a);}
$('cancel').onclick=()=>{if(!busy)return;job++;engine?.terminate();engine=null;setBusy(false);status(0,'Đã hủy. Video nguồn không thay đổi.');};
$('start').onclick=async()=>{
 if(busy||!file)return;const f=file,id=++job,method=$('method').value,quality=$('quality').value;
 if(!['lanczos','bicubic'].includes(method)||!['master','balanced'].includes(quality))return;
 setBusy(true);clearOutput();$('original').pause();status(1,'Đang tải bộ xử lý video…');
 let ff,worker,logs=[];
 const ensure=()=>{if(id!==job)throw Error('Đã hủy.');};
 try{
  const base='https://cdn.jsdelivr.net/npm/@ffmpeg/ffmpeg@0.12.15/dist/esm/',core='https://cdn.jsdelivr.net/npm/@ffmpeg/core@0.12.10/dist/esm/';
  const {FFmpeg}=await import(base+'index.js');ensure();ff=new FFmpeg();engine=ff;
  worker=URL.createObjectURL(new Blob(['import '+JSON.stringify(base+'worker.js')+';'],{type:'text/javascript'}));
  ff.on('log',({message})=>{logs.push(message);if(logs.length>30)logs.shift();});
  await ff.load({classWorkerURL:worker,coreURL:core+'ffmpeg-core.js',wasmURL:core+'ffmpeg-core.wasm'},{signal:AbortSignal.timeout(90000)});ensure();
  await ff.createDir('/source');await ff.writeFile('/source/input.mp4',new Uint8Array(await f.arrayBuffer()));ensure();
  status(5,'Kiểm định video nguồn và đếm khung hình…');const a=await probe(ff,'/source/input.mp4','input.json');ensure();const raw=video(a);if(raw)$('source-info').textContent=f.name+' · '+raw.width+' × '+raw.height+' · '+raw.avg_frame_rate+' FPS';const v=checkInput(a),d=duration(a,v),g=inputGeometry(v.width,v.height);
  $('source-info').textContent=f.name+' · '+v.width+' × '+v.height+' · '+v.avg_frame_rate+' FPS · '+d.toFixed(2)+' giây · '+frames(v)+' frame'+(g.mode==='cover_center_crop'?' · lệch '+g.aspect_error_pct.toFixed(3)+'% · cắt mép UHD (trái/phải/trên/dưới): '+[g.crop_left,g.crop_right,g.crop_top,g.crop_bottom].join('/')+' px':' · 16:9 chuẩn');
  status(10,'Đang upscale 4K…');let latest=10;const onProgress=({time})=>{if(id!==job)return;if(Number.isFinite(time)){latest=Math.max(latest,Math.min(87,10+77*time/1e6/d));status(latest,'Đang upscale 4K… '+Math.floor(latest)+'%');}};
  ff.on('progress',onProgress);const code=await ff.exec(argsFor(a,v,method,quality));ff.off('progress',onProgress);ensure();if(code!==0)throw Error('FFmpeg không mã hóa được clip.');
  status(90,'Kiểm định kích thước, thời lượng, FPS, frame và màu…');const b=await probe(ff,'output.mp4','output.json');ensure();const checks=validate(a,b),y=video(b);
  const data=await ff.readFile('output.mp4');ensure();if(!data.byteLength)throw Error('Đầu ra rỗng.');
  const blob=new Blob([data],{type:'video/mp4'}),name=f.name.replace(/\.mp4$/i,'')+'_WNC_4K';
  const report={status:'technical_pass',source:f.name,source_resolution:[v.width,v.height],output_resolution:[y.width,y.height],source_fps:v.avg_frame_rate,output_fps:y.avg_frame_rate,source_frames:frames(v),output_frames:frames(y),source_duration:d,output_duration:duration(b,y),method,quality,version:3,geometry:g,checks,size_bytes:blob.size,visual_qa:'manual_pending',youtube_2160p:'not_verified',youtube_4k_badge:'not_verified'};
  resultURL=URL.createObjectURL(blob);$('result').src=resultURL;reportURL=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
  link(resultURL,name+'.mp4','Tải MP4 4K');link(reportURL,name+'.qa.json','Tải báo cáo QA');$('qa').hidden=false;$('qa').textContent=JSON.stringify(report,null,2);status(100,'Đã đạt kiểm định kỹ thuật UHD. Hãy xem và duyệt chất lượng hình ảnh.');
 }catch(e){if(id===job){status(0,'Lỗi: '+(e?.message||String(e))+' — không xuất file chưa đạt QA.');$('qa').hidden=false;$('qa').textContent=[e?.stack||String(e),...logs].join('\n');}}
 finally{try{ff?.terminate();}catch(_){}if(worker)URL.revokeObjectURL(worker);if(id===job){engine=null;setBusy(false);}}
};
window.addEventListener('pagehide',()=>{try{engine?.terminate();}catch(_){}});
setBusy(false);
