const $=id=>document.getElementById(id),v=$('final-video'),s=$('final-status');
let url=null;
const ids=['final-start','final-middle','final-end'];
function buttons(enabled){for(const id of ids)$(id).disabled=!enabled;}
$('final-file').onchange=()=>{v.pause();v.removeAttribute('src');v.load();if(url)URL.revokeObjectURL(url);url=null;buttons(false);const f=$('final-file').files[0];if(!f){s.textContent='Chưa chọn video.';return;}url=URL.createObjectURL(f);s.textContent='Đang đọc metadata cục bộ…';v.src=url;};
v.onloadedmetadata=()=>{const d=v.duration,valid=Number.isFinite(d)&&d>0,uhd=v.videoWidth===3840&&v.videoHeight===2160;s.textContent=v.videoWidth+' × '+v.videoHeight+' · '+(valid?(d/3600).toFixed(4)+' giờ':'thời lượng không xác định')+' · '+(uhd?'Đạt kích thước UHD hiển thị':'Không đạt UHD')+' · Chưa kiểm định codec, frame hoặc toàn bộ file.';buttons(valid);};
v.onerror=()=>{buttons(false);s.textContent='Không đọc được video trong trình duyệt; dùng FFprobe cục bộ.';};
[0,.5,.999].forEach((p,i)=>{$(ids[i]).onclick=()=>{if(!Number.isFinite(v.duration))return;v.pause();v.currentTime=Math.min(v.duration*p,Math.max(0,v.duration-.1));};});
window.addEventListener('pagehide',()=>{if(url)URL.revokeObjectURL(url);});
