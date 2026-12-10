/* ---- video feed: ledger summary for the TIGER video system (donor names, donation totals, meals, projects; no phones, no per-donor amounts, no expenses) ---- */
const VF={timer:null,last:"",busy:false,err:"",at:""};
const VF_PROJECT="vtdbiaqelymjrdtajvdc";
function videoFeed(){
  const today=todayIST(),R=p=>Math.round((+p||0)/100),sum=a=>a.reduce((s,r)=>s+r.amount,0);
  const wk=from=>{const to=addDays(from,6),D=S.dons.filter(r=>r.status==="VERIFIED"&&r.date>=from&&r.date<=to&&r.date<=today);
    const names=[];for(const r of [...D].sort((a,b)=>a.date.localeCompare(b.date))){const n=String(r.donor_name||"").trim();if(n&&!names.includes(n))names.push(n);}
    return {from,to,donation_total:R(sum(D)),donation_count:D.length,donors:names};};
  const ws=reportWeek(today,hourIST()),cur=weekStart(today),ym=today.slice(0,7),ms=monthStatement(S.dons,S.exps,S.meals,ym);
  const since=addDays(today,-60),seen=new Set(),recent=[];
  for(const r of S.dons.filter(r=>r.status==="VERIFIED"&&r.date>=since&&r.date<=today).sort((a,b)=>b.date.localeCompare(a.date))){const n=String(r.donor_name||"").trim();if(n&&!seen.has(n)){seen.add(n);recent.push({name:n,date:r.date,purpose:r.purpose||""});}}
  return {
    generated_at:new Date(Date.now()+330*60000).toISOString().slice(0,19)+"+05:30",
    week:wk(ws),prev_week:wk(addDays(ws,-7)),current_week:cur!==ws?wk(cur):null,
    month:{month:ym,donation_total:R(ms.don),donation_count:ms.donN,fridays:ms.meals.fridays,people_fed:ms.meals.people},
    fridays:mealRows(S.meals,S.exps,"all").filter(r=>r.date<=today&&(r.served||r.menu)).slice(0,12).map(r=>({date:r.date,served:r.served||0,menu:r.menu||""})),
    recent_donors:recent.slice(0,60),
    projects:S.projects.filter(p=>p.status!=="VOID").map(p=>({name:p.name,kind:p.kind||"",status:p.status==="DONE"?"শেষ":"চলছে",start_date:p.start_date||"",end_date:p.end_date||"",beneficiaries:+p.beneficiaries||0})),
    settings:{place:(S.set&&S.set.place)||"সিউড়ি",friday_count:(S.set&&S.set.friday_count)||0}
  };
}
function scheduleFeed(){if(!(S.got.d&&S.got.e)||S.ro)return;clearTimeout(VF.timer);VF.timer=setTimeout(pushFeed,4000);}
async function pushFeed(){
  if(!FD.mcp||VF.busy)return;
  let data;try{data=videoFeed();}catch(e){VF.err="ভিডিওর তথ্য তৈরি হয়নি: "+(e&&e.message||e);return;}
  const key=JSON.stringify({...data,generated_at:""});if(key===VF.last)return;
  const json=JSON.stringify(data);let tag;do{tag="$tv"+Math.random().toString(36).slice(2,8)+"$";}while(json.includes(tag));
  const sql="insert into public.tiger_video_feed (id,data,updated_at) values ('latest',"+tag+json+tag+"::jsonb,now()) on conflict (id) do update set data=excluded.data,updated_at=now()";
  VF.busy=true;
  try{await FD.mcp.callTool("Supabase","execute_sql",{project_id:VF_PROJECT,query:sql},{cache:false});VF.last=key;VF.err="";VF.at=new Date().toISOString();}
  catch(e){const c=e&&e.code;VF.err=c==="server_not_connected"?"ভিডিওর জন্য খাতার তথ্য যাচ্ছে না: claude.ai-তে Supabase connector যুক্ত নেই।":c==="not_granted"||c==="consent_required"||c==="approval_required"?"ভিডিওর জন্য খাতার তথ্য যাচ্ছে না: Supabase ব্যবহারের অনুমতি (Allow) দেওয়া হয়নি। অ্যাপটা বন্ধ করে আবার খুলে Allow চাপুন।":"ভিডিওর জন্য খাতার তথ্য পাঠানো যায়নি ("+(c||"অজানা")+")। পরে আবার চেষ্টা হবে।";}
  finally{VF.busy=false;const w=$("vf-warn");if(w){w.hidden=!VF.err;w.textContent=VF.err;}}
}
