/* Single-input Live Studio. Preview and session plan only; no upload, credentials or broadcast. */
(()=>{
'use strict';
const $=id=>document.getElementById(id),v=$('video');
let source=null,serial=0;
const pad=n=>String(n).padStart(2,'0');
function vnParts(t){const p=new Date(t+7*3600000);return p.toISOString().slice(0,16)}
function schedule(){
 const hours=Number($('hours').value),minutes=Number($('minutes').value);
 const duration=hours*3600+minutes*60;
 const now=Date.now(),mode=$('when').value;
 const s=$('startAt').value;
 const start=mode==='now'?now:Date.parse(s+':00+07:00');
 const valid=Number.isInteger(hours)&&Number.isInteger(minutes)&&hours>=0&&hours<=24&&minutes>=0&&minutes<=59&&duration>=60&&duration<=86400&&Number.isFinite(start)&&(mode==='now'||start>now);
 return {duration,start,end:start+duration*1000,mode,valid};
}
function refresh(){
 const s=schedule(),r=source,ready=!!(r?.loaded&&Number.isFinite(r.duration)&&r.duration>0);
 const profile=$('profile').value,w=profile==='4k'?3840:1920,h=profile==='4k'?2160:1080;
 const geometry=ready&&r.width===w&&r.height===h;
 const length=ready&&Math.abs(r.duration-600)<=1;
 $('startAt').disabled=s.mode==='now';
 $('endAt').textContent=s.valid?vnParts(s.end).replace('T',' · ')+' (VN)':'—';
 $('loops').textContent=ready&&s.valid?(s.duration/r.duration).toFixed(2)+' vòng':'—';
 $('sourceCheck').textContent=!ready?'Chưa đọc nguồn':!geometry?'Độ phân giải không khớp cấu hình':!length?'Cần MP4 khoảng 10 phút (600 ± 1 giây)':'Đạt kích thước và thời lượng sơ bộ';
 $('sourceCheck').className=ready&&geometry&&length?'muted':'lock';
 $('play').disabled=!ready;$('stop').disabled=!ready;
 $('save').disabled=!(ready&&geometry&&length&&s.valid&&$('rights').checked&&$('review').checked&&$('title').value.trim());
 $('status').textContent='CHƯA KẾT NỐI ENCODER';
 return {s,r,profile};
}
function reset(){
 serial++;v.pause();v.removeAttribute('src');v.load();if(source?.url)URL.revokeObjectURL(source.url);source=null;v.hidden=true;$('empty').hidden=false;$('rights').checked=false;$('review').checked=false;
}
$('videoFile').addEventListener('change',()=>{
 reset();const f=$('videoFile').files[0];if(!f){$('videoStatus').textContent='Chưa chọn MP4';refresh();return}
 if(!/\.mp4$/i.test(f.name)||!f.size){$('videoStatus').textContent='Chỉ nhận MP4 không rỗng';refresh();return}
 const r={name:f.name,size:f.size,url:URL.createObjectURL(f),loaded:false};source=r;const id=serial;
 v.onloadedmetadata=()=>{if(id!==serial||source!==r)return;r.loaded=true;r.duration=v.duration;r.width=v.videoWidth;r.height=v.videoHeight;$('videoStatus').textContent=r.name+' · '+r.width+'×'+r.height+' · '+r.duration.toFixed(2)+' giây · '+(r.size/1048576).toFixed(1)+' MiB';refresh()};
 v.onerror=()=>{if(id!==serial)return;r.loaded=false;$('videoStatus').textContent='Không đọc được MP4. Kiểm tra codec.';refresh()};
 v.src=r.url;v.muted=false;v.loop=true;v.hidden=false;$('empty').hidden=true;$('videoStatus').textContent='Đang đọc metadata…';v.load();refresh();
});
$('play').onclick=async()=>{try{v.muted=false;v.loop=true;await v.play();$('message').textContent='Đang xem thử nguyên bản hình và âm trong MP4. Không truyền lên YouTube.'}catch{$('message').textContent='Trình duyệt không phát được MP4.'}};
$('stop').onclick=()=>{v.pause();try{v.currentTime=0}catch{}$('message').textContent='Đã dừng xem thử.'};
for(const id of ['title','profile','hours','minutes','when','startAt','rights','review'])$(id).addEventListener('input',refresh);
$('save').onclick=()=>{const {s,r,profile}=refresh();if($('save').disabled)return;
const d={schema:'wnc_live_master_session_v1',title:$('title').value.trim(),source:{filename:r.name,size_bytes:r.size,width:r.width,height:r.height,duration_s:r.duration,mode:'complete_av_master',preserve_embedded_audio:true,loop_av_together:true},schedule:{mode:s.mode,timezone:'Asia/Ho_Chi_Minh',start_at_utc:s.mode==='scheduled'?new Date(s.start).toISOString():null,duration_s:s.duration,end_at_utc:s.mode==='scheduled'?new Date(s.end).toISOString():null},output:{profile,target_fps:30,transport:'rtmps',visibility:'public',visibility_requires_manual_youtube_confirmation:true,copy_if_compatible:true},owner_attestations:{rights_checked:true,av_loop_reviewed:true},encoder_validation:'PENDING',production_approved:false,storage:'local_only'};
const u=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download='wnc-live-master-session.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),3000);$('message').textContent='Đã tải kế hoạch phiên. Chưa đặt lịch thực tế hay gửi tín hiệu YouTube.'};
$('startAt').value=vnParts(Date.now()+3600000);
window.addEventListener('pagehide',reset);refresh();
})();
