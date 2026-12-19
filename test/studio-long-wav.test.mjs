import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {mkdtemp,mkdir,open,readdir,stat,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';

const engine=readFileSync(new URL('../studio-engine.js',import.meta.url),'utf8');
function extract(a,b){const start=engine.indexOf(a),end=engine.indexOf(b,start);assert.ok(start>=0&&end>start);return engine.slice(start,end);}
const resize=extract('function resizeMixDuration(', 'const streamPrompt');
const wav=extract('async function openLongWavStorage(', 'const videoEnabled');
const bounds=extract('function clipOffset(', 'function scheduleTrack(');
const clamp=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
class RangeFile{
  constructor(path,start,size){this.path=path;this.start=start;this.size=size;}
  slice(begin=0,end=this.size,type=''){return new RangeFile(this.path,this.start+begin,Math.max(0,Math.min(end,this.size)-begin));}
  async arrayBuffer(){
    const bytes=new Uint8Array(this.size);
    const file=await open(this.path,'r');
    try{const {bytesRead}=await file.read(bytes,0,this.size,this.start);assert.equal(bytesRead,this.size);return bytes.buffer;}
    finally{await file.close();}
  }
}
class FileHandle{
  constructor(path){this.path=path;this.kind='file';}
  async getFile(){return new RangeFile(this.path,0,(await stat(this.path)).size);}
  async createWritable(){
    const file=await open(this.path,'w');let position=0;
    return {async write(data){const view=data instanceof ArrayBuffer?new Uint8Array(data):new Uint8Array(data.buffer,data.byteOffset,data.byteLength);const {bytesWritten}=await file.write(view,0,view.byteLength,position);assert.equal(bytesWritten,view.byteLength);position+=bytesWritten;},close:()=>file.close(),abort:()=>file.close()};
  }
}
class Directory{
  constructor(path){this.path=path;this.kind='directory';}
  async getDirectoryHandle(name,{create=false}={}){const p=join(this.path,name);if(create)await mkdir(p,{recursive:true});return new Directory(p);}
  async getFileHandle(name){return new FileHandle(join(this.path,name));}
  async removeEntry(name,{recursive=false}={}){return rm(join(this.path,name),{recursive,force:true});}
  async *entries(){for(const item of await readdir(this.path,{withFileTypes:true}))yield [item.name,item.isDirectory()?new Directory(join(this.path,item.name)):new FileHandle(join(this.path,item.name))];}
}
// This fixture tests the production accumulation, storage/cleanup and PCM writer
// with a timerange-aware fake audio renderer, not real Web Audio signal quality.
class Offline{
  constructor(channels,count,rate){this.count=count;this.rate=rate;this.events=[];}
  async startRendering(){
    const [l,r]=[new Float32Array(this.count),new Float32Array(this.count)];
    for(const e of this.events){
      const start=Math.max(0,Math.round((e.start-e.from)*this.rate));
      const end=Math.min(this.count,Math.round((e.end-e.from)*this.rate));
      for(let i=start;i<end;i++){l[i]+=e.left;r[i]+=e.right;}
    }
    return {getChannelData:i=>i?r:l};
  }
}
function harness(root,threshold=900,fail=false){
  const navigator={storage:{getDirectory:async()=>new Directory(root),estimate:async()=>({quota:20e9,usage:0})}};
  const window={OfflineAudioContext:Offline};
  const assets=[{name:'bed'},{name:'event'}];
  const decodeRecording=async i=>{if(fail && i===1)throw Error('fixture failure');return {duration:1,left:i?.25:.125,right:i?.125:.0625};};
  const make=new Function('navigator','window','FileSystemFileHandle','assets','decodeRecording','LONG_MIX_SECONDS','clamp','tr',bounds+resize+wav+`
    function scheduleTrack(offline,buffer,t,from,to,base,length){
      const duration=clipDuration(t,buffer.duration,length);
      offline.events.push({from,start:Math.max(t.start,from),end:Math.min(t.start+duration,to),left:buffer.left*t.gain,right:buffer.right*t.gain});
    }
    return {buildWav,resizeMixDuration};
  `);
  return make(navigator,window,FileHandle,assets,decodeRecording,threshold,clamp,s=>s);
}
test('30-minute selection extends only loop beds which cover previous end',()=>{
  const {resizeMixDuration}=harness('/unused');
  const p={length:600,tracks:[{start:0,duration:600,loop:true},{start:50,duration:5,loop:false},{start:20,duration:40,loop:true},{start:0,loop:true}]};
  resizeMixDuration(p,1800);assert.equal(p.length,1800);assert.deepEqual(p.tracks.map(x=>x.duration),[1800,5,40,undefined]);
  resizeMixDuration(p,600);assert.equal(p.tracks[0].duration,1800);assert.equal(p.length,600);
  resizeMixDuration(p,NaN);assert.equal(p.length,600);
});
test('file-backed 30-minute WAV has exact PCM length, sound after 20m, and no scratch left',async()=>{
  const root=await mkdtemp(join(tmpdir(),'wnc-wav-test-'));
  try{
    const a={asset:0,start:0,duration:1800,gain:.8,loop:true};
    const b={asset:1,start:1200,duration:1,gain:.4,loop:false};
    const {buildWav}=harness(root);
    const output=await buildWav({length:1800,master:1,tracks:[a,b]},()=>{});
    assert.equal(output.duration,1800);assert.equal(output.blob.size,317520044);assert.equal(output.silence,0);assert.equal(output.clipped,false);
    const h=new DataView(await output.blob.slice(0,44).arrayBuffer());
    assert.equal(h.getUint16(22,true),2);assert.equal(h.getUint32(24,true),44100);assert.equal(h.getUint16(34,true),16);assert.equal(h.getUint32(40,true),317520000);
    for(const [t,expected] of [[.5,3277],[600.5,3277],[1200.5,6553],[1201.5,3277],[1799.5,3277]]){
      const start=44+Math.round(t*44100)*4, d=new DataView(await output.blob.slice(start,start+4).arrayBuffer());
      assert.ok(Math.abs(d.getInt16(0,true)-expected)<=1,'sample at '+t);
    }
    const sessions=await readdir(join(root,'wnc-wav-exports'));
    assert.equal(sessions.length,1);
    assert.deepEqual(await readdir(join(root,'wnc-wav-exports',sessions[0])),['mix.wav']);
    const short={length:35.1,master:.8,tracks:[{...a,duration:35.1},{...b,start:29.8}]};
    const mem=await buildWav(short,()=>{});
    const file=await harness(root,0).buildWav(short,()=>{});
    assert.deepEqual(new Uint8Array(await mem.blob.arrayBuffer()),new Uint8Array(await file.blob.arrayBuffer()));
    await assert.rejects(harness(root,0,true).buildWav(short,()=>{}),/fixture failure/);
    assert.equal((await readdir(join(root,'wnc-wav-exports'))).length,2);
  }finally{await rm(root,{recursive:true,force:true});}
});
