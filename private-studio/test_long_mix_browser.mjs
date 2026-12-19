import assert from 'node:assert/strict';
import {readFileSync, existsSync, mkdtempSync, rmSync} from 'node:fs';
import {createServer} from 'node:http';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {chromium} from 'playwright';

const engine=readFileSync(new URL('../studio-engine.js',import.meta.url),'utf8');
const html=readFileSync(new URL('../index.html',import.meta.url),'utf8');
assert.equal(html,readFileSync(new URL('../vi/index.html',import.meta.url),'utf8'));
assert.match(html,/<option value="30">30 phút<\/option>/);
assert.match(engine,/const DEFAULT_MIX_SECONDS = 1800;/);
function extract(a,b){
  const start=engine.indexOf(a),end=engine.indexOf(b,start);
  assert.ok(start>=0&&end>start,a);
  return engine.slice(start,end);
}
const resize=extract('function resizeMixDuration(', 'const streamPrompt');
const scheduling=extract('function clipOffset(', 'async function play(');
const wav=extract('async function openLongWavStorage(', 'const videoEnabled');
const harness=`
const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
const tr=s=>s;
const assets=[{name:'test-bed'},{name:'test-event'}];
let decoded=0;
async function decodeRecording(i,decoder){
  decoded++;
  const buffer=decoder.createBuffer(2,44100,44100);
  // Distinct deterministic sources; no external audio or credentials.
  buffer.getChannelData(0).fill(i===0?.125:.25);
  buffer.getChannelData(1).fill(i===0?.0625:.125);
  return buffer;
}
${resize}
${scheduling}
${wav}
`;
const server=createServer((req,res)=>{
  res.writeHead(200,{'Content-Type':'text/html'});res.end('<!doctype html><title>Long mix test</title>');
});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
const profile=mkdtempSync(join(tmpdir(),'wnc-long-wav-'));
let browser;
try{
  const executablePath=['/usr/bin/google-chrome','/usr/bin/chromium'].find(existsSync);
  browser=await chromium.launchPersistentContext(profile,{executablePath,headless:true,args:['--autoplay-policy=no-user-gesture-required','--no-sandbox']});
  const page=browser.pages()[0]||await browser.newPage();
  await page.goto('http://127.0.0.1:'+server.address().port);
  console.log('Persistent browser OPFS quota:',await page.evaluate(()=>navigator.storage.estimate()));
  const result=await page.evaluate(async code=>{
    const run=new Function('LONG_MIX_SECONDS',code+`
      return {buildWav,resizeMixDuration};
    `);
    const memory=run(900), disk=run(0);
    const old={length:600,tracks:[
      {start:0,duration:600,loop:true},
      {start:100,duration:20,loop:false},
      {start:200,duration:20,loop:true},
      {start:0,loop:true}
    ]};
    memory.resizeMixDuration(old,1800);
    const short={length:35.1,master:.8,tracks:[
      {asset:0,start:0,duration:35.1,gain:.6,loop:true,fadeIn:1.5,fadeOut:1.5},
      {asset:1,start:29.5,duration:.7,gain:.4,loop:false,pan:.2,fadeIn:.1,fadeOut:.15}
    ]};
    // Compare the new file-backed and existing memory output bit-for-bit
    // across a 30-second block boundary, including fades and pan.
    const a=await memory.buildWav(short,()=>{}),b=await disk.buildWav(short,()=>{});
    const aa=new Uint8Array(await a.blob.arrayBuffer()),bb=new Uint8Array(await b.blob.arrayBuffer());
    let equal=aa.length===bb.length;
    for(let i=0;equal&&i<aa.length;i++)if(aa[i]!==bb[i])equal=false;
    const project={length:1800,master:1,tracks:[
      {asset:0,start:0,duration:1800,gain:.8,loop:true},
      {asset:1,start:1200,duration:1,gain:.4,loop:false},
    ]};
    const full=await memory.buildWav(project,()=>{});
    const header=new DataView(await full.blob.slice(0,44).arrayBuffer());
    async function sampleAt(seconds){
      const p=44+Math.floor(seconds*44100)*4;
      const d=new DataView(await full.blob.slice(p,p+4).arrayBuffer());
      return [d.getInt16(0,true),d.getInt16(2,true)];
    }
    const sampleTimes=[.5,599.5,600.5,1199.5,1200.5,1201.5,1799.5];
    const samples=[];
    for(const t of sampleTimes)samples.push(await sampleAt(t));
    const dir=await (await navigator.storage.getDirectory()).getDirectoryHandle('wnc-wav-exports');
    const remaining=[];
    for await(const [name,h] of dir.entries()){
      if(h.kind==='directory')for await(const [n] of h.entries())remaining.push(n);
    }
    return {equal,extended:old.tracks.map(t=>t.duration??null),duration:full.duration,
      size:full.blob.size,rate:header.getUint32(24,true),channels:header.getUint16(22,true),
      bits:header.getUint16(34,true),pcmBytes:header.getUint32(40,true),clipped:full.clipped,
      silence:full.silence,samples,remaining};
  },harness);
  assert.deepEqual(result.extended,[1800,20,20,null]);
  assert.equal(result.equal,true);
  assert.equal(result.duration,1800);
  assert.equal(result.size,317520044);
  assert.equal(result.rate,44100);
  assert.equal(result.channels,2);
  assert.equal(result.bits,16);
  assert.equal(result.pcmBytes,317520000);
  assert.equal(result.clipped,false);
  assert.equal(result.silence,0);
  for(let i=0;i<result.samples.length;i++){
    const expected=i===4?[6553,3277]:[3277,1638];
    assert.ok(result.samples[i].every((s,j)=>Math.abs(s-expected[j])<=1),JSON.stringify(result.samples));
  }
  assert.ok(result.remaining.length>=2&&result.remaining.every(n=>n==='mix.wav'));
  console.log('PASS real Chromium Web Audio + OPFS 30-minute Stereo WAV:',JSON.stringify(result));
}finally{await browser?.close();server.close();rmSync(profile,{recursive:true,force:true});}
