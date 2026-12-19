import assert from 'node:assert/strict';
import {spawn,execFileSync} from 'node:child_process';
import {randomBytes} from 'node:crypto';
import {existsSync} from 'node:fs';
import {chromium} from 'playwright';
import {setTimeout as sleep} from 'node:timers/promises';
const host='http://127.0.0.1:8765',password=randomBytes(24).toString('hex');
const server=spawn('python',['private-studio/server.py'],{env:{...process.env,PORT:'8765',LOCAL_TEST:'1',OWNER_USERNAME:'test-owner',OWNER_PASSWORD:password,OWNER_PASSWORD_HASH:''},stdio:['ignore','ignore','inherit']});
let browser;
try{
  for(let i=0;i<100;i++){try{if((await fetch(host+'/healthz')).ok)break}catch{}await sleep(100);}
  const executablePath=['/usr/bin/google-chrome','/usr/bin/chromium'].find(existsSync);
  browser=await chromium.launch({executablePath,headless:true,args:['--autoplay-policy=no-user-gesture-required']});
  const context=await browser.newContext({acceptDownloads:true,viewport:{width:1440,height:960}});
  const page=await context.newPage();
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(host+'/');
  await page.locator('[name=username]').fill('test-owner');
  await page.locator('[name=password]').fill(password);
  await page.getByRole('button',{name:'Đăng nhập',exact:true}).click();
  await page.waitForURL(host+'/');
  assert.equal(await page.locator('html').getAttribute('lang'),'vi');
  assert.equal(await page.locator('h1').textContent(),'Phòng phối âm thiên nhiên');
  for(const id of ['av-live-preview','video-input','render-video','mux-video','video-prompt','render','open-project','minutes'])assert.equal(await page.locator('#'+id).count(),1,id);
  assert.equal(await page.locator('#minutes').isEnabled(),true);
  assert.equal(await page.locator('#minutes').inputValue(),'30');
  assert.equal(await page.locator('#duration-preset').inputValue(),'30');
  const durationProject={title:'Kiểm thử kéo dài 10 → 30 phút',length:600,master:.5,tracks:[
    {assetKey:'audio/forest-stream-real.mp3',start:0,duration:600,gain:.25,loop:true,mute:false},
    {assetKey:'audio/waterfall-real.mp3',start:120,duration:18,gain:.1,loop:false,mute:false}
  ]};
  await page.locator('#open-project').setInputFiles({name:'duration.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(durationProject))});
  await page.waitForFunction(()=>document.querySelector('#title').value==='Kiểm thử kéo dài 10 → 30 phút');
  assert.equal(await page.locator('#duration-preset').inputValue(),'10');
  await page.locator('#duration-preset').selectOption('30');
  assert.equal(await page.locator('#minutes').inputValue(),'30');
  assert.equal(await page.locator('#seek').getAttribute('max'),'1800');
  assert.match(await page.locator('#time').textContent(),/30:00/);
  const saved=await page.evaluate(()=>JSON.parse(localStorage.getItem('wnc.studio.project.v1')));
  assert.equal(saved.tracks[0].duration,1800);
  assert.equal(saved.tracks[1].duration,18);
  assert.equal(saved.tracks[1].start,120);
  console.log('PASS 30-minute selection and legacy project duration preservation');

  await page.locator('#elite-trial-status').waitFor({timeout:90000});
  assert.match(await page.locator('#elite-trial-status').textContent(),/457\/457/);
  assert.equal(await page.locator('#library-group').inputValue(),'elite-trial');
  const project={title:'Kiểm thử trang chủ',length:6,master:.5,tracks:[{assetKey:'audio/forest-stream-real.mp3',start:0,gain:.25,loop:true,mute:false}]};
  await page.locator('#open-project').setInputFiles({name:'test.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(project))});
  await page.waitForFunction(()=>document.querySelector('#title').value==='Kiểm thử trang chủ');
  assert.equal(await page.locator('#minutes').inputValue(),'0.1');
  assert.equal(await page.locator('#layer-count').textContent(),'1 lớp');
  await page.locator('#render').click();
  await page.waitForFunction(()=>document.querySelector('#audio-result a[download]'),null,{timeout:90000});
  console.log('PASS real R2 audio, six-second WAV render, root JSON and 457 Elite');
  await page.goto(host+'/vi/');
  assert.equal(await page.locator('#title').inputValue(),'Kiểm thử trang chủ');
  await page.goto(host+'/vi/dual-scene/');
  for(const id of ['scene-A','scene-B'])await page.frameLocator('#'+id).locator('#video-studio').waitFor({timeout:30000});
  // Exercise actual pinned FFmpeg WASM, not just native FFmpeg or route checks.
  const clip=execFileSync('ffmpeg',['-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc2=size=320x180:rate=24','-t','0.5','-c:v','libx264','-pix_fmt','yuv420p','-movflags','frag_keyframe+empty_moov','-f','mp4','pipe:1'],{maxBuffer:1048576});
  await page.goto(host+'/upscale/');
  await page.locator('#source').setInputFiles({name:'wasm-test.mp4',mimeType:'video/mp4',buffer:clip});
  await page.locator('#start').click();
  await page.waitForFunction(()=>document.querySelector('#downloads a[download]')||document.querySelector('#status').textContent.startsWith('Lỗi:'),null,{timeout:180000});
  const msg=await page.locator('#status').textContent();
  assert.match(msg,/Đã đạt kiểm định kỹ thuật UHD/,msg+' '+await page.locator('#qa').textContent());
  const qa=JSON.parse(await page.locator('#qa').textContent());
  assert.deepEqual(qa.output_resolution,[3840,2160]);
  assert.equal(qa.source_frames,qa.output_frames);
  assert.equal(qa.output_frames,12);
  console.log('PASS real WASM 4K encode and decoded frame QA');
  assert.deepEqual(errors,[]);
  console.log('PASS Vietnamese legacy alias, same-origin authenticated dual scene and shared project storage');
}finally{await browser?.close();server.kill();}
