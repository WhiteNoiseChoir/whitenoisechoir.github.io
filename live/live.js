/* Standalone audition-only Live Studio. No RTMP, credentials, private index or upload. */
(() => {
'use strict';
const $=id=>document.getElementById(id), media='https://media.whitenoisechoir.com/';
const names={water:'Sông suối',insects:'Côn trùng',amphibians:'Ếch & lưỡng cư',fire:'Lửa',night_birds:'Chim đêm',other_wildlife:'Động vật khác',soundscapes:'Không gian thiên nhiên',weather:'Mưa & thời tiết',wind:'Gió'};
const raw=/^asset-library\/(?:commons|raw|kenney|cc0-github-mirror)\/sha256\/([a-f0-9]{2})\/([a-f0-9]{64})\.(?:mp3|wav|m4a|aac|flac|ogg|oga|opus|webm|mp4)$/i;
const built=/^audio\/[a-z0-9-]+\.mp3$/;
const denied=new Set(['r2-d8c86d8fae649e7b7938d73134b0b77592e64bc33ab258a922c50f702def8c63','r2-c7f275e6d02069f8f45f20b6c5e5dfdaa3cfc1d908e8498da111f158a15bf74b']);
const license=new Set(['CC0','CC0-1.0','PUBLIC DOMAIN','PUBLIC-DOMAIN','CC-BY-3.0','CC-BY-4.0']);
let rows=[],byKey=new Map(),tracks=[],active=[],generation=0,videoUrl=null,ready=false,playing=false,loading=false,context=null,monitor=null;
const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
const safeSource=v=>{try{const u=new URL(v);return u.protocol==='https:'&&!u.username&&!u.password&&!(u.hostname==='www.inaturalist.org'&&u.pathname.replace(/\/$/,'')==='/observations/384097330')}catch{return false}};
function validate(row,key,isBuilt=false){
  if(!row||row.key!==key||!row.name||!Number.isFinite(row.duration)||row.duration<=0||row.duration>86400)return false;
  if(isBuilt)return built.test(key);
  const m=raw.exec(key),l=String(row.license||'').toUpperCase();
  return !!(m&&m[1]===m[2].slice(0,2)&&row.id==='r2-'+m[2]&&!denied.has(row.id)&&license.has(l)&&safeSource(row.source)&&(!l.startsWith('CC-BY')||(row.credit&&safeSource(row.licenseUrl))));
}
async function json(url){const r=await fetch(url,{cache:'no-store',signal:AbortSignal.timeout(30000)});if(!r.ok||!(r.headers.get('content-type')||'').includes('json'))throw Error('HTTP '+r.status);return r.json()}
function resolve(data,pub){
  if(data.schema!=='wnc_elite_studio_trial_v1'||!Array.isArray(data.members)||!Array.isArray(data.fallback)||data.members.length!==457||new Set(data.members.map(x=>x.key)).size!==457)throw Error('Elite index không đúng 457 nguồn');
  const fallback=new Map(data.fallback.map(x=>[x.key,x]));
  const published=new Map((typeof studioPublishedAssets!=='undefined'?studioPublishedAssets:[]).map(x=>[x.key,x]));
  const remote=new Map(pub.map(x=>[x.key,x]));
  return data.members.map(m=>{
    const b=published.get(m.key),p=remote.get(m.key),f=fallback.get(m.key);
    const candidate=[b,p,f].find(x=>validate(x,m.key,x===b&&built.test(m.key)));
    return {key:m.key,group:m.group,name:candidate?.name||m.key,license:candidate?.license||'Cần đối chiếu',duration:candidate?.duration||0,aliases:candidate?.aliases||'',source:candidate?.source||'',credit:candidate?.credit||'',available:!!candidate,assetRef:raw.test(m.key)?'r2-'+raw.exec(m.key)[2]:undefined};
  });
}
function msg(s){$('message').textContent=s}
function button(label,fn){const b=el('button',label);b.type='button';b.addEventListener('click',fn);return b}
function renderCatalog(){
  const term=$('search').value.trim().toLocaleLowerCase('vi'),g=$('group').value;
  const filtered=rows.filter(r=>(!g||r.group===g)&&[r.name,r.aliases,r.group,names[r.group],r.key].join(' ').toLocaleLowerCase('vi').includes(term));
  $('matches').textContent=filtered.length+'/'+rows.length;
  const fragment=document.createDocumentFragment();
  for(const r of filtered){
    const item=el('div',undefined,'asset'),line=el('div',undefined,'row');
    line.append(el('span',r.name,'name'));
    const listen=button('Nghe',()=>audition(r)),add=button('+ Thêm',()=>addTrack(r));listen.disabled=add.disabled=!r.available;
    line.append(listen,add);item.append(line,el('small',(names[r.group]||r.group)+' · '+r.license+' · '+(r.available?Math.round(r.duration)+'s · phối thử':'Chờ metadata')));
    fragment.append(item);
  }
  $('catalog').replaceChildren(fragment);
}
function sourceUrl(r){if(!r.available||!byKey.has(r.key))throw Error('Nguồn không hợp lệ');return media+r.key}
function audition(r){
  const a=$('audition');stop();a.src=sourceUrl(r);a.volume=.5;a.play().then(()=>msg('Nghe nguồn: '+r.name+' · chưa duyệt phát hành')).catch(()=>msg('Không phát được nguồn: '+r.name+' (kiểm tra mạng/CORS).'));
}
function addTrack(r){if(!r.available||tracks.length>=32){msg('Tối đa 32 lớp có metadata hợp lệ.');return}stop();tracks.push({key:r.key,gain:.25,loop:true,mute:false});renderTracks()}
function updateGains(){
  const master=Number($('master').value)/100;
  const sum=tracks.reduce((n,t)=>n+(t.mute?0:t.gain),0);
  const scale=master/Math.max(1,sum);
  active.forEach(x=>{if(x.node)x.node.gain.value=x.t.mute?0:x.t.gain*scale;else x.audio.volume=x.t.mute?0:x.t.gain*scale});
  $('masterValue').textContent=Math.round(master*100)+'%';
  $('gainNote').textContent=sum>1?'Đã giảm tổng gain khi nghe thử để hạn chế clipping.':'Gain nghe thử theo tỷ lệ bản phối.';
}
function renderTracks(){
  const frag=document.createDocumentFragment();
  tracks.forEach((t,i)=>{
    const r=byKey.get(t.key),box=el('div',undefined,'track'),line=el('div',undefined,'row');
    line.append(el('span',r?.name||t.key,'name'),button('Xóa',()=>{stop();tracks.splice(i,1);renderTracks()}));
    const controls=el('div',undefined,'row'),range=el('input');range.type='range';range.min='0';range.max='100';range.value=String(Math.round(t.gain*100));range.setAttribute('aria-label','Gain '+(r?.name||t.key));
    const out=el('span',range.value+'%');range.addEventListener('input',()=>{t.gain=Number(range.value)/100;out.textContent=range.value+'%';updateGains()});
    for(const [key,label] of [['loop','Lặp'],['mute','Tắt tiếng']]){
      const l=el('label'),c=el('input');c.type='checkbox';c.checked=t[key];c.addEventListener('change',()=>{t[key]=c.checked;active.filter(x=>x.t===t).forEach(x=>{x.audio.loop=t.loop});updateGains()});l.append(c,document.createTextNode(' '+label));controls.append(l);
    }
    controls.prepend(range,out);box.append(line,controls);frag.append(box);
  });
  $('tracks').replaceChildren(frag);$('trackCount').textContent=tracks.length+'/32';
  $('play').disabled=!tracks.length||loading||playing;$('stop').disabled=!loading&&!playing;
  $('export').disabled=!tracks.length;updateGains();
}
function stop(){
  generation++;loading=false;playing=false;
  for(const x of active){x.audio.pause();x.audio.removeAttribute('src');x.audio.load();try{x.node?.disconnect();x.source?.disconnect()}catch{}}
  active=[];$('audition').pause();$('video').pause();renderTracks();
}
async function play(){
  if(!tracks.length||loading||playing)return;
  stop();const token=++generation;loading=true;renderTracks();msg('Đang mở '+tracks.length+' lớp âm thanh…');
  try{
    const Audio=window.AudioContext||window.webkitAudioContext;
    if(Audio){context=context||new Audio();await context.resume()}
    if(token!==generation)return;
    if(context){monitor=monitor||context.createGain();try{monitor.disconnect()}catch{}monitor.connect(context.destination)}
    const pending=tracks.filter(t=>!t.mute).map(t=>{
      const a=new AudioElement(),x={t,audio:a};a.crossOrigin='anonymous';a.loop=t.loop;a.preload='auto';a.src=sourceUrl(byKey.get(t.key));
      if(context){x.source=context.createMediaElementSource(a);x.node=context.createGain();x.source.connect(x.node).connect(monitor)}
      active.push(x);return a;
    });
    if(!pending.length)throw Error('Không có lớp đang bật');
    updateGains();
    const settled=await Promise.allSettled(pending.map(a=>Promise.race([a.play(),new Promise((_,reject)=>setTimeout(()=>reject(Error('timeout')),25000))])));
    if(token!==generation)return;
    if(settled.some(x=>x.status==='rejected'))throw Error(settled.filter(x=>x.status==='rejected').length+' lớp không phát được; đã dừng toàn bộ');
    loading=false;playing=true;renderTracks();msg('Đang nghe phối thử '+pending.length+' lớp. Chưa xác minh loop mẫu hoặc loudness phát hành.');
    if(videoUrl)$('video').play().catch(()=>msg('Âm thanh đang phát; trình duyệt chưa tự phát video.'));
  }catch(e){if(token===generation){stop();msg(String(e.message||e))}}
}
function AudioElement(){return document.createElement('audio')}
function exportProject(){
  const data={title:$('title').value.trim().slice(0,100)||'Live Nature Mix',length:600,master:Number($('master').value)/100,videoPrompt:'',tracks:tracks.map(t=>({assetKey:t.key,...(byKey.get(t.key)?.assetRef?{assetRef:byKey.get(t.key).assetRef}:{}),start:0,gain:t.gain,loop:t.loop,mute:t.mute}))};
  const u=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=el('a');a.href=u;a.download='wnc-live-mix.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),5000);
}
async function importProject(file){
  try{
    if(!ready||!file||file.size>1024*1024)throw Error('Chờ catalog hoặc chọn JSON dưới 1 MB');
    const d=JSON.parse(await file.text());
    if(d.length!==600||!Array.isArray(d.tracks)||d.tracks.length>32)throw Error('Chỉ nhận JSON 600 giây, tối đa 32 lớp');
    const supported=new Set(['asset','assetKey','assetRef','start','gain','loop','mute','label']);
    const next=d.tracks.map(t=>{
      if(Object.keys(t).some(k=>!supported.has(k))||t.start!==0||!Number.isFinite(t.gain)||t.gain<0||t.gain>1||typeof t.loop!=='boolean'||typeof t.mute!=='boolean')throw Error('JSON có timeline/DSP chưa hỗ trợ; hãy mở bằng Studio chính');
      const r=byKey.get(t.assetKey)||rows.find(x=>x.assetRef&&x.assetRef===t.assetRef);
      if(!r?.available||(t.assetRef&&r.assetRef!==t.assetRef))throw Error('Nguồn không thuộc kho Elite hoặc assetRef không khớp');
      return {key:r.key,gain:t.gain,loop:t.loop,mute:t.mute};
    });
    stop();tracks=next;$('title').value=typeof d.title==='string'?d.title.slice(0,100):'Live Nature Mix';$('master').value=Number.isFinite(d.master)?Math.round(Math.max(0,Math.min(1,d.master))*100):70;renderTracks();msg('Đã mở JSON phối thử. Không thay đổi dự án Studio chính.');
  }catch(e){msg('Không nhập được: '+e.message)}
}
$('videoFile').addEventListener('change',()=>{
  const f=$('videoFile').files[0];if(!f)return;stop();if(videoUrl)URL.revokeObjectURL(videoUrl);
  videoUrl=URL.createObjectURL(f);const v=$('video');v.src=videoUrl;v.hidden=false;$('videoEmpty').hidden=true;$('videoStatus').textContent='Video trên máy · chưa duyệt quyền và loop · không tải lên';v.load();
});
$('video').addEventListener('loadedmetadata',()=>{$('videoStatus').textContent='Video local · '+$('video').videoWidth+'×'+$('video').videoHeight+' · '+$('video').duration.toFixed(1)+' giây · chưa duyệt'});
$('video').addEventListener('error',()=>{$('videoStatus').textContent='Không đọc được video local.'});
$('search').addEventListener('input',renderCatalog);$('group').addEventListener('change',renderCatalog);
$('master').addEventListener('input',updateGains);$('play').addEventListener('click',play);$('stop').addEventListener('click',()=>{stop();msg('Đã dừng nghe thử')});
$('clear').addEventListener('click',()=>{stop();tracks=[];renderTracks();msg('Đã xóa lớp trong phiên này')});
$('export').addEventListener('click',exportProject);$('import').addEventListener('change',e=>{importProject(e.target.files[0]);e.target.value=''});
window.addEventListener('pagehide',()=>{stop();if(videoUrl)URL.revokeObjectURL(videoUrl)});
async function init(){
  try{
    const data=await json('/data/elite-studio-trial-v1.json');
    let pub=[];try{const p=await json(media+'studio-public-catalog/v1.json');if(p.schema==='wnc_public_studio_catalog_v1'&&p.version===1&&Array.isArray(p.rows)&&p.rows.length<=100000)pub=p.rows}catch{}
    rows=resolve(data,pub);byKey=new Map(rows.map(r=>[r.key,r]));
    const groups=[...new Set(rows.map(r=>r.group))];for(const g of groups){const o=el('option',(names[g]||g)+' ('+rows.filter(r=>r.group===g).length+')');o.value=g;$('group').append(o)}
    $('total').textContent=rows.length;$('resolved').textContent=rows.filter(r=>r.available).length+'/'+rows.length;
    $('catalogState').textContent='Đã đối chiếu metadata; chưa kiểm tra phát từng nguồn.';ready=true;renderCatalog();renderTracks();msg('Chọn âm thanh để nghe và phối thử.');
  }catch(e){$('catalogState').textContent='Không tải được kho: '+e.message;msg('Kho chưa sẵn sàng. Thử tải lại trang.')}
}
init();
})();