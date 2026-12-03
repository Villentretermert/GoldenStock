// Run rendering in a fresh process, separate from export/finalizer WASM state.
import fs from 'node:fs/promises';
import path from 'node:path';
import {spawn,spawnSync} from 'node:child_process';
import {slides as content} from '../assets/project_overview_content.mjs';
const slides=process.env.GS_LAYOUT_PROOF==='1'?[content[0],content[1],content[2],content[5],content[31],content[54]]:content;
const review=JSON.parse(await fs.readFile('assets/project_review.json','utf8'));
const root=process.cwd(),build=path.join(root,review.build_dir,'deck');
const finalPath=path.join(root,'deliverables',process.env.GS_DECK_NAME||review.deck_name||`GoldenStock-Project-Overview-${review.artifact_tag||review.date}-final.pptx`);
try{
 let next=0,completed=0;
 async function renderNext(){
  while(next<slides.length){
   const number=++next,output=path.join(build,`slide-${String(number).padStart(2,'0')}.png`);
   await new Promise((resolve,reject)=>{
    const child=spawn(process.execPath,[path.join(root,'scripts/render_project_slide.mjs'),finalPath,output,String(number),String(slides.length)],{env:process.env,windowsHide:true,stdio:['ignore','ignore','pipe']});
    let error='';child.stderr.on('data',chunk=>{error=(error+chunk).slice(-4000);});
    child.on('error',reject);child.on('close',code=>code===0?resolve():reject(Error(`Slide ${number} failed: ${error}`)));
   });
   if(++completed%8===0||completed===slides.length)console.log('Rendered '+completed+' / '+slides.length);
  }
 }
 await Promise.all([renderNext(),renderNext()]);
 await fs.writeFile(path.join(build,'slide-index.json'),JSON.stringify(slides.map((s,i)=>({slide:i+1,title:s.title,kind:s.kind,source:s.source})),null,2));
 const narrative=['# GoldenStock: полный обзор проекта',`Дата: ${review.date_label}. Текстовое сопровождение локальной презентации на ${slides.length} слайдов.`,`Функциональный кандидат: ${review.candidate_commit}. 32/36 DONE технически, GS-001/004/023/024 REVIEW. Реальная приёмка NO-GO.`];
 slides.forEach((s,i)=>narrative.push(`\n## ${i+1}. ${s.title}\n`,...s.body.map(v=>Array.isArray(v)?v.join(' — '):v),s.note||'',`\nИсточники: ${s.source}.`));
 await fs.writeFile(path.join(root,`docs/PROJECT_OVERVIEW_${review.date}.md`),narrative.join('\n\n'));
 // Viewing PDF uses the inspected final PNGs; the PPTX remains editable.
 const pdf=spawnSync(path.join(root,'.venv/Scripts/python.exe'),[path.join(root,'scripts/build_project_pdf.py'),finalPath],{stdio:'inherit'});
 if(pdf.status!==0)throw Error('PDF viewing copy failed');
 console.log('Rendered all final slides and created the PDF viewing copy.');
}catch(error){console.error(error.message);process.exitCode=1;}
