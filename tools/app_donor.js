/* ---- donor honour videos: switch, donor photo & self-described details (only with consent; id is a hash, never a phone) ---- */
const DP={docs:{}};
const sqlLit=s=>{s=String(s==null?"":s);let t;do{t="$dp"+Math.random().toString(36).slice(2,8)+"$";}while(s.includes(t));return t+s+t;};
async function dpId(key){return (await fdSha("tiger-donor:"+key)).slice(0,20);}
function donKey(r){return waNumber(r.phone||"")||("n:"+String(r.donor_name||"").trim().toLowerCase());}
async function donorDonations(){
  const today=todayIST(),since=addDays(today,-60),out=[],cache={};
  for(const r of S.dons.filter(r=>r.status==="VERIFIED"&&r.date>=since&&r.date<=today).sort((a,b)=>b.date.localeCompare(a.date)).slice(0,200)){
    const k=donKey(r),id=cache[k]||(cache[k]=await dpId(k));
    out.push({donor_id:id,name:String(r.donor_name||"").trim(),date:r.date,amount:Math.round(r.amount/100),purpose:r.purpose||"",full_sponsor:!!r.full_sponsor});
  }
  return out;
}
function renderDM(){const b=$("dm-btn");if(!b)return;const on=!!(S.vset&&S.vset.donor_mode);b.setAttribute("aria-pressed",String(on));b.className="btn"+(on?" p":"");b.textContent=on?"🎖️ দাতা সম্মান ভিডিও: চালু":"🎖️ দাতা সম্মান ভিডিও: বন্ধ";}
$("dm-btn").onclick=()=>{if(S.ro)return;const on=!!(S.vset&&S.vset.donor_mode);
  confirmBox(on?"বন্ধ করলে আবার সাধারণ ভিডিও হবে (দানের অঙ্ক ছাড়া)।":"চালু করলে যতদিন চালু থাকবে, রোজের ভিডিও হবে শুধু দাতাদের নিয়ে — নাম, দানের অঙ্ক, আর যাঁরা রাজি তাঁদের ছবি ও পরিচয়সহ।",
    on?"হ্যাঁ, বন্ধ করুন":"হ্যাঁ, চালু করুন",async()=>{const d={donor_mode:!on,updated_at:new Date().toISOString()};await S.db.doc("settings/video").set(d);await logA("দাতা সম্মান ভিডিও "+(on?"বন্ধ":"চালু"),"settings","video",{after:d});});};
async function shrinkPhoto(file){
  const url=URL.createObjectURL(file);
  try{const img=await new Promise((ok,no)=>{const i=new Image();i.onload=()=>ok(i);i.onerror=()=>no(new Error("ছবি খোলা গেল না"));i.src=url;});
    const s=Math.min(1,1000/Math.max(img.naturalWidth,img.naturalHeight)),c=document.createElement("canvas");
    c.width=Math.max(1,Math.round(img.naturalWidth*s));c.height=Math.max(1,Math.round(img.naturalHeight*s));
    c.getContext("2d").drawImage(img,0,0,c.width,c.height);
    return c.toDataURL("image/jpeg",0.82).split(",")[1];}
  finally{URL.revokeObjectURL(url);}
}
const supaErr=x=>{const c=x&&x.code;return c==="server_not_connected"?"claude.ai-তে Supabase connector যুক্ত নেই।":c==="not_granted"||c==="consent_required"||c==="approval_required"?"Supabase ব্যবহারের অনুমতি (Allow) দেওয়া হয়নি। অ্যাপটা বন্ধ করে আবার খুলে Allow চাপুন।":c?"সেভ হয়নি ("+c+")। আবার চেষ্টা করুন।":errText(x);};
function profileForm(d){
  const pd=DP.docs[d.key]||{};
  const file=mk("input",{type:"file",accept:"image/*",id:"pf-file"});
  const det=mk("textarea",{id:"pf-det",rows:"3",placeholder:"যেমন: বয়স ৪৫, স্কুলশিক্ষক, সিউড়ির বাসিন্দা"});det.value=pd.details||"";
  const ok=mk("input",{type:"checkbox",id:"pf-ok",style:"width:26px;height:26px;min-height:26px;flex:none"});ok.checked=!!pd.consent;
  const prev=mk("img",{alt:"",style:"max-width:180px;max-height:180px;border-radius:12px;display:none"});
  file.onchange=()=>{const f=file.files&&file.files[0];if(f){prev.src=URL.createObjectURL(f);prev.style.display="block";}};
  const e=mk("div",{class:"err"});
  const save=mk("button",{class:"btn p big",type:"button",onclick:async ev=>{const b=ev.currentTarget;
    if(!FD.mcp)return e.textContent="এখানে সেভ করা যাচ্ছে না। claude.ai-তে নিজের অ্যাকাউন্টে অ্যাপটা খুলুন।";
    if(!ok.checked)return e.textContent="দাতা রাজি থাকলে তবেই টিক দিন। টিক ছাড়া সেভ হবে না।";
    const f=file.files&&file.files[0],txt=det.value.trim().replace(/\s+/g," ").slice(0,500);
    if(!f&&!pd.has_photo&&!txt)return e.textContent="ছবি বা বৈশিষ্ট্য — অন্তত একটা দিন।";
    const bad=badPaper("",txt,"")||(/\d{10}/.test(toEn(txt).replace(/[\s-]/g,""))?"ফোন নম্বর এখানে লিখবেন না।":"");if(bad)return e.textContent=bad;
    b.disabled=true;e.textContent="সেভ হচ্ছে…";
    try{const photo=f?await shrinkPhoto(f):null,id=await dpId(d.key);
      const sql="insert into public.tiger_donor_profiles (id,name,details,photo,consent,updated_at) values ("+sqlLit(id)+","+sqlLit(d.name)+","+sqlLit(txt)+","+(photo?sqlLit(photo):"null")+",true,now()) on conflict (id) do update set name=excluded.name,details=excluded.details,photo=coalesce(excluded.photo,tiger_donor_profiles.photo),consent=true,updated_at=now()";
      await FD.mcp.callTool("Supabase","execute_sql",{project_id:VF_PROJECT,query:sql},{cache:false});
      const doc={key:d.key,name:d.name,details:txt,has_photo:!!(photo||pd.has_photo),consent:true,updated_at:new Date().toISOString()};
      await S.db.doc("donor_profiles/"+id).set(doc);await logA("দাতার ছবি ও পরিচয়: "+d.name,"donor",id,{});
      dlg.close();}catch(x){e.textContent=supaErr(x);b.disabled=false;}}},"সেভ করুন");
  const acts=mk("div",{class:"acts"},save);
  if(pd.consent)acts.append(mk("button",{class:"btn",type:"button",style:"color:var(--red);border-color:rgba(220,38,38,.5)",onclick:()=>confirmBox("'"+d.name+"'-এর ছবি ও পরিচয় মুছে ফেলবেন? এরপর ভিডিওতে আর দেখানো হবে না।","হ্যাঁ, মুছে ফেলুন",async()=>{
    if(!FD.mcp)throw new Error("mcp");const id=await dpId(d.key);
    await FD.mcp.callTool("Supabase","execute_sql",{project_id:VF_PROJECT,query:"delete from public.tiger_donor_profiles where id="+sqlLit(id)},{cache:false});
    await S.db.doc("donor_profiles/"+id).delete();await logA("দাতার ছবি ও পরিচয় মোছা: "+d.name,"donor",id,{});})},"🗑️ মুছে ফেলুন"));
  openDlg("ছবি ও পরিচয়: "+d.name,
    mk("p",{class:"note",style:"margin:0"},"দাতা রাজি থাকলে তবেই দিন। এই ছবি আর লেখা ভিডিওতে সবাই দেখবে। ফোন নম্বর কোথাও যাবে না।"),
    pd.has_photo?mk("p",{class:"note",style:"margin:0;color:var(--green);font-size:15px"},"✓ ছবি আগে দেওয়া আছে। নতুন ছবি দিলে বদলে যাবে।"):null,
    field("দাতার ছবি (ক্যামেরা বা গ্যালারি)",file),prev,
    field("দাতার বৈশিষ্ট্য (ইচ্ছে হলে)",det,"দাতা যতটুকু বলেছেন — বয়স, কী কাজ করেন ইত্যাদি। ভিডিওতে ঠিক এটুকুই বলা হবে। ফোন, আধার বা ঠিকানা লিখবেন না।"),
    mk("label",{style:"display:flex;gap:10px;align-items:center;font-weight:600"},ok,"দাতা ছবি ও তথ্য ভিডিওতে দেখাতে রাজি"),e,acts);
}
