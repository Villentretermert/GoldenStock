// Isolate each page render for independently inspectable output.
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const runtime=process.env.GS_RUNTIME_ROOT;
const {PresentationFile,FileBlob,registerPdfFontFace}=await import(pathToFileURL(path.join(runtime,'node/node_modules/@oai/artifact-tool/dist/artifact_tool.mjs')));
for(const [weight,file]of[[400,'arial.ttf'],[700,'arialbd.ttf']])registerPdfFontFace({family:'Arial',style:'normal',weight,source:new Uint8Array(await fs.readFile(path.join(process.env.WINDIR,'Fonts',file)))});
const [filename,output,rawNumber,rawCount]=process.argv.slice(2);
const number=Number(rawNumber),count=Number(rawCount);
if(!Number.isInteger(number)||number<1||number>count)throw Error('Invalid slide number');
const presentation=await PresentationFile.importPptx(await FileBlob.load(filename));
if(presentation.slides.items.length!==count)throw Error('Final slide count differs from the reviewed outline');
const blob=await presentation.export({slide:presentation.slides.getItem(number-1),format:'png',scale:1});
await fs.writeFile(output,new Uint8Array(await blob.arrayBuffer()));
