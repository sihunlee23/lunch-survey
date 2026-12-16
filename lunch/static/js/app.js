/* 희망 급식 메뉴 / 건의사항 조사 — 프론트엔드
   아티팩트 스크립트를 Flask REST API(fetch) 방식으로 이전했다.
   - 저장소(onSnapshot) → /api/state 5초 폴링
   - 비밀번호 비교 → /api/login (서버 검증)
   - 사용자 입력은 항상 esc() 또는 textContent로만 출력 */
'use strict';

/* 모바일 세로 카드형 게시판: 각 칸에 머리글 이름을 data-l로 붙인다 (아티팩트와 동일) */
new MutationObserver(()=>{for(const c of document.querySelectorAll('.stack td:not([data-l])')){let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}).observe(document,{childList:true,subtree:true});

{
const $=s=>document.querySelector(s);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=iso=>{const d=new Date(iso);return !iso||isNaN(d)?'-':`${d.getFullYear()}.${String(d.getMonth()+1).padStart(2,'0')}.${String(d.getDate()).padStart(2,'0')}`};
const t=v=>{const n=Date.parse(v);return isNaN(n)?0:n};
const meta=n=>document.querySelector(`meta[name="${n}"]`)?.content||'';

let CSRF=meta('csrf-token');
const POLL_MS=Math.max(1000,parseInt(meta('poll-ms'),10)||5000);
const S={role:null,me:{name:'',dept:''},rev:null,data:null,tab:null,open:new Set(),drafts:{},rejId:null,rejOpen:false,meT:0,meDirty:false,meSaving:null};
let toastT=0,pollT=0,inflight=null,again=false;

function banner(txt){const b=$('#banner');b.textContent=txt||'';b.classList.toggle('hide',!txt)}
function toast(txt){const el=$('#toast');el.textContent=txt;el.classList.remove('hide');clearTimeout(toastT);toastT=setTimeout(()=>el.classList.add('hide'),3200)}
const meOk=()=>S.me.name.trim()&&S.me.dept.trim();
const hue=id=>{let h=0;for(const c of String(id))h=(h*31+c.charCodeAt(0))>>>0;return h};
const myVote=(k,id)=>S.role==='staff'&&!!S.data&&(k==='m'?S.data.my_votes.menus:S.data.my_votes.suggestions).includes(id);

/* ---------- 서버 통신 ---------- */
class ApiError extends Error{constructor(msg,status,data){super(msg);this.status=status;this.data=data||{}}}
async function api(method,url,body){
 const opt={method,credentials:'same-origin',headers:{'Accept':'application/json'}};
 if(method!=='GET')opt.headers['X-CSRFToken']=CSRF;
 if(body!==undefined){opt.headers['Content-Type']='application/json';opt.body=JSON.stringify(body)}
 let res;
 try{res=await fetch(url,opt)}
 catch(e){throw new ApiError('서버에 연결할 수 없습니다. 서버가 켜져 있는지, 네트워크 상태를 확인해 주세요.',0)}
 let data=null;
 if(res.status!==204){try{data=await res.json()}catch(e){data=null}}
 if(!res.ok){
  const msg=(data&&data.error)||'요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.';
  if(res.status===401&&url!=='/api/login')toLogin(msg);
  throw new ApiError(msg,res.status,data);
 }
 return data;
}

/* ---------- 상태 새로고침 (폴링) ---------- */
async function refresh(force){
 if(!S.role)return;
 if(inflight){if(force)again=true;return inflight}
 inflight=(async()=>{
  try{
   const q=(!force&&S.rev!=null)?`?rev=${S.rev}`:'';
   const d=await api('GET','/api/state'+q);
   banner('');
   if(d.changed){S.rev=d.rev;S.data=d;render()}
  }catch(e){
   if(e.status!==401)banner('서버에서 데이터를 불러오지 못했습니다. 보이는 내용이 최신이 아닐 수 있어요. 잠시 후 자동으로 다시 시도합니다.');
  }finally{inflight=null}
  if(again){again=false;await refresh(true)}
 })();
 return inflight;
}
function startPolling(){clearInterval(pollT);pollT=setInterval(()=>{if(!document.hidden&&S.role)refresh()},POLL_MS)}
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&S.role)refresh()});

/* ---------- 탭 ---------- */
const TABS={staff:[['reg','✏️ 등록하기'],['wall','📌 요청 메뉴 벽'],['picked','🎉 선정 메뉴 벽'],['board','📮 건의사항 게시판']],
 admin:[['am','🍳 메뉴 요청 관리'],['as','💬 건의사항 관리'],'|',['wall','📌 요청 메뉴 벽'],['picked','🎉 선정 메뉴 벽'],['board','📮 건의사항 게시판']]};
function renderTabs(){
 $('#tabs').innerHTML=TABS[S.role].map(x=>x==='|'?'<span class="sep" aria-hidden="true"></span>':`<button type="button" role="tab" data-tab="${x[0]}" aria-selected="${S.tab===x[0]}">${x[1]}</button>`).join('');
 document.querySelectorAll('.panel').forEach(p=>p.classList.toggle('hide',p.id!=='p-'+S.tab));
 $('#meBox').classList.toggle('hide',S.role!=='staff');
}

/* ---------- 렌더 ---------- */
function noteCard(m,mode){
 const c=m.votes,h=hue(m.id),r=((h>>3)%7-3)*0.9;
 let foot='';
 if(mode==='wall'){
  if(S.role==='admin')foot=`<button class="vote" type="button" disabled>👍 추천 <b>${c}</b></button>`;
  else if(myVote('m',m.id))foot=`<button class="vote" type="button" disabled>✅ 추천 완료 <b>${c}</b></button>`;
  else foot=`<button class="vote" type="button" data-vote="m:${esc(m.id)}">👍 추천 <b>${c}</b></button>`;
 }else if(mode==='picked'){foot=`<span class="date">📅 제공 날짜: 추후 공지 예정</span><span class="meta">👍 추천 ${c}</span>`}
 else{foot=`<div class="why"><b>사유</b> · ${esc(m.reason||'-')}</div><span class="meta">👍 추천 ${c}</span>`}
 return `<article class="note c${h%4}" style="--r:${r}deg">${mode==='picked'?'<span class="stamp">선정됨<br>🎉</span>':''}
  <h3>${esc(m.name)}</h3><p class="cm">${esc(m.comment||'')}</p>
  <span class="meta">${esc(m.author)} · ${fmt(m.created_at)}</span>${foot}</article>`;
}

function render(){
 if(!S.role)return;
 const a=document.activeElement,aid=a&&a.id,s0=a&&a.selectionStart,s1=a&&a.selectionEnd;
 const D=S.data,loading=!D;
 const pend=D?D.menus.pending:[],pick=D?D.menus.selected:[],rej=D?D.menus.rejected:[],sugs=D?D.suggestions:[];
 const sm=D?D.summary:{};
 $('#stats').innerHTML=[['🍽️',sm.requested,'요청 메뉴'],['🎉',sm.selected,'선정 메뉴'],['📮',sm.suggestions,'건의사항'],['✅',sm.answered,'답변 완료']]
  .map(x=>`<div class="stat"><span class="ic" aria-hidden="true">${x[0]}</span><div><b>${loading?'-':esc(x[1])}</b><span>${x[2]}</span></div></div>`).join('');
 const empty=txt=>`<div class="empty">${txt}</div>`;

 $('#p-wall').innerHTML=`<div class="ph"><div><h2>📌 요청 메뉴 벽</h2><p>마음에 드는 메뉴에 👍를 눌러 주세요. 추천이 많은 순서로 붙어 있어요.</p></div></div>
  <div class="cork">${pend.length?`<div class="notes">${pend.map(m=>noteCard(m,'wall')).join('')}</div>`:empty(loading?'불러오는 중…':'아직 대기 중인 메뉴가 없어요. 첫 메뉴를 요청해 보세요! 🍜')}</div>`;

 $('#p-picked').innerHTML=`<div class="ph"><div><h2>🎉 선정 메뉴 벽</h2><p>다음 달 급식에 반영될 메뉴입니다.</p></div></div>
  <div class="cork picked">${pick.length?`<div class="notes">${pick.map(m=>noteCard(m,'picked')).join('')}</div>`:empty(loading?'불러오는 중…':'아직 선정된 메뉴가 없어요.')}</div>
  <details class="rej"><summary>🙅 비선정 메뉴 (${rej.length})</summary><div class="in">${rej.length?`<div class="notes" style="padding-top:12px">${rej.map(m=>noteCard(m,'rej')).join('')}</div>`:'<p style="color:var(--muted)">비선정된 메뉴가 없어요.</p>'}</div></details>`;
 const det=$('#p-picked details');if(S.rejOpen)det.open=true;det.addEventListener('toggle',()=>S.rejOpen=det.open);

 $('#p-board').innerHTML=`<div class="ph"><div><h2>📮 건의사항 게시판</h2><p>추천이 많은 순, 같으면 최신순입니다. 제목을 누르면 본문과 답변이 펼쳐져요.</p></div></div>
  ${sugs.length?`<div class="tbl"><table class="stack"><thead><tr><th class="n">번호</th><th>제목</th><th>작성자</th><th>등록일</th><th>추천</th><th>처리 상태</th></tr></thead><tbody>${sugs.map(s=>{
   const c=s.votes,o=S.open.has(String(s.id));
   const vb=S.role==='admin'?`<button class="vbtn" type="button" disabled>👍 ${c}</button>`:myVote('s',s.id)?`<button class="vbtn" type="button" disabled>✅ 추천 완료 ${c}</button>`:`<button class="vbtn" type="button" data-vote="s:${esc(s.id)}">👍 ${c}</button>`;
   return `<tr><td class="n">${esc(s.no)}</td><td><button class="ttl" type="button" data-open="${esc(s.id)}" aria-expanded="${o}">${o?'▾':'▸'} ${esc(s.title)}</button></td><td>${esc(s.author)}</td><td class="d">${fmt(s.created_at)}</td><td>${vb}</td><td>${s.reply?'<span class="badge done">답변 완료</span>':'<span class="badge wait">답변 대기</span>'}</td></tr>`+
   (o?`<tr class="detail"><td colspan="6" data-l=""><p class="body">${esc(s.body)}</p>${s.reply?`<div class="reply"><b>🧑‍🍳 관리자 답변</b> <span class="d">${fmt(s.replied_at)}</span><p class="body" style="margin:6px 0 0">${esc(s.reply)}</p></div>`:'<div class="reply none">아직 답변이 등록되지 않았어요.</div>'}</td></tr>`:'');
  }).join('')}</tbody></table></div>`:`<div class="empty" style="background:var(--card);color:var(--ink)">${loading?'불러오는 중…':'등록된 건의사항이 없어요.'}</div>`}`;

 if(S.role==='admin'){
  const done=[...pick,...rej];
  $('#p-am').innerHTML=`<div class="ph"><div><h2>🍳 메뉴 요청 관리</h2><p>대기 중인 메뉴를 추천 수 순서로 보여 줍니다.</p></div><div class="acts"><a class="btn ghost sm" href="/api/admin/export/menus.csv" download>⬇ CSV 내보내기</a></div></div>
   <div class="list">${pend.length?pend.map(m=>`<div class="row"><div><h3>${esc(m.name)} <span class="cnt">👍 ${m.votes}</span></h3><p>${esc(m.comment||'코멘트 없음')} · ${esc(m.author)} · ${fmt(m.created_at)}</p></div>
    <div class="acts"><button class="btn green sm" type="button" data-act="pick:${esc(m.id)}">선정</button><button class="btn sm" type="button" data-act="rej:${esc(m.id)}">비선정</button></div></div>`).join(''):`<div class="row"><p>${loading?'불러오는 중…':'대기 중인 메뉴가 없습니다.'}</p></div>`}</div>
   <h3 class="sub">처리 완료</h3>
   <div class="list">${done.length?done.map(m=>`<div class="row"><div><h3>${esc(m.name)} ${m.status==='selected'?'<span class="badge pick">선정됨</span>':'<span class="badge wait">비선정</span>'}</h3><p>👍 ${m.votes} · ${esc(m.author)}${m.status==='rejected'?' · 사유: '+esc(m.reason||'-'):''}</p></div>
    <div class="acts"><button class="btn ghost sm" type="button" data-act="back:${esc(m.id)}">↩ 대기로 되돌리기</button></div></div>`).join(''):'<div class="row"><p>처리한 메뉴가 없습니다.</p></div>'}</div>`;
  const sl=[...sugs].sort((a,b)=>(!!a.reply-!!b.reply)||b.votes-a.votes||t(b.created_at)-t(a.created_at));
  $('#p-as').innerHTML=`<div class="ph"><div><h2>💬 건의사항 관리</h2><p>답변 대기 글이 위에 옵니다. 등록한 답변은 언제든 수정할 수 있어요.</p></div><div class="acts"><a class="btn ghost sm" href="/api/admin/export/suggestions.csv" download>⬇ CSV 내보내기</a></div></div>
   <div class="list">${sl.length?sl.map(s=>{const k='rp-'+s.id,v=S.drafts[s.id]??s.reply??'';return `<div class="row srow"><div><h3>${esc(s.title)} ${s.reply?'<span class="badge done">답변 완료</span>':'<span class="badge wait">답변 대기</span>'}</h3>
    <p>${esc(s.author)} · ${fmt(s.created_at)} · 👍 ${s.votes}</p><p class="body" style="color:var(--ink);margin-top:8px">${esc(s.body)}</p></div>
    <div><label class="f" for="${esc(k)}">관리자 답변</label><textarea id="${esc(k)}" data-draft="${esc(s.id)}" maxlength="1500" placeholder="답변을 입력하세요">${esc(v)}</textarea></div>
    <div class="acts"><button class="btn green sm" type="button" data-act="reply:${esc(s.id)}">${s.reply?'답변 수정':'답변 등록'}</button></div></div>`}).join(''):`<div class="row"><p>${loading?'불러오는 중…':'건의사항이 없습니다.'}</p></div>`}</div>`;
 }
 if(aid){const n=document.getElementById(aid);if(n&&n!==a){n.focus();try{n.setSelectionRange(s0,s1)}catch(e){}}}
}

/* ---------- 로그인 ---------- */
function showLogin(msg){
 $('#app').classList.add('hide');$('#login').classList.remove('hide');
 $('#pwMsg').textContent=msg||'';$('#pw').focus();
}
function toLogin(msg){
 if(!S.role)return;
 S.role=null;S.data=null;S.rev=null;S.drafts={};S.open.clear();clearInterval(pollT);closeOv();
 showLogin(msg);
}
function enter(me){
 S.role=me.role;S.me={name:me.name||'',dept:me.dept||''};S.rev=null;S.data=null;
 S.tab=S.role==='admin'?'am':'reg';
 $('#meName').value=S.me.name;$('#meDept').value=S.me.dept;
 $('#login').classList.add('hide');$('#app').classList.remove('hide');
 const m=$('#modeTag');m.textContent=S.role==='admin'?'🔑 관리자 모드':'🙂 직원 모드';m.className='mode'+(S.role==='admin'?' admin':'');
 renderTabs();render();window.scrollTo(0,0);
 refresh(true);startPolling();
}
$('#loginForm').addEventListener('submit',async e=>{
 e.preventDefault();const btn=e.submitter||$('#loginForm button');
 const pw=$('#pw').value.trim();
 if(!pw){$('#pwMsg').textContent='비밀번호를 입력해 주세요.';$('#pw').focus();return}
 btn.disabled=true;
 try{
  const r=await api('POST','/api/login',{password:pw});
  if(r.csrf_token)CSRF=r.csrf_token;
  $('#pwMsg').textContent='';$('#pw').value='';
  enter(await api('GET','/api/me'));
 }catch(err){$('#pwMsg').textContent=err.message;$('#pw').select()}
 finally{btn.disabled=false}
});
$('#logout').addEventListener('click',async()=>{
 try{await api('POST','/api/logout')}catch(e){}
 S.role=null;S.data=null;S.rev=null;clearInterval(pollT);
 showLogin('');
});

/* ---------- 내 정보 (0.5초 뒤 서버 세션에 저장) ---------- */
async function saveMe(){
 clearTimeout(S.meT);
 if(!S.meDirty||S.role!=='staff')return S.meSaving;
 S.meDirty=false;
 const p=(async()=>{
  try{await api('PUT','/api/me',{name:S.me.name,dept:S.me.dept});await refresh(true)}
  catch(e){if(e.status!==401)toast(e.message)}
 })();
 S.meSaving=p;await p;if(S.meSaving===p)S.meSaving=null;
}
async function flushMe(){await saveMe();if(S.meSaving)await S.meSaving}
for(const [id,k] of [['#meName','name'],['#meDept','dept']]){
 const el=$(id);
 el.addEventListener('input',()=>{S.me[k]=el.value;S.meDirty=true;clearTimeout(S.meT);S.meT=setTimeout(saveMe,500)});
}

/* ---------- 등록 ---------- */
document.querySelectorAll('input[name=kind]').forEach(r=>r.addEventListener('change',()=>{const m=$('input[name=kind]:checked').value==='menu';$('#fMenu').classList.toggle('hide',!m);$('#fSug').classList.toggle('hide',m);$('#regMsg').textContent=''}));
function dupMessage(msg,existing){
 msg.textContent='';
 if(existing&&existing.status==='selected'){msg.textContent='이미 선정된 메뉴입니다. 선정 메뉴 벽에서 확인해 주세요! 🎉';return}
 msg.append('이미 요청된 메뉴입니다. 추천해 주세요! ');
 const b=document.createElement('button');b.className='btn ghost sm';b.type='button';
 b.dataset.tab=existing&&existing.status==='rejected'?'picked':'wall';b.textContent='벽으로 가기';msg.append(b);
}
$('#regForm').addEventListener('submit',async e=>{
 e.preventDefault();const msg=$('#regMsg');msg.className='msg no';msg.textContent='';
 if(!meOk()){msg.textContent='위의 이름과 소속 부서를 먼저 입력해 주세요.';(S.me.name.trim()?$('#meDept'):$('#meName')).focus();return}
 const kind=$('input[name=kind]:checked').value,anonymous=$('#anon').checked;
 const btn=e.submitter||$('#regForm button[type=submit]');
 let url,body,focusEl;
 if(kind==='menu'){
  const name=$('#mName').value.trim();
  if(!name){msg.textContent='메뉴명을 입력해 주세요.';$('#mName').focus();return}
  url='/api/menus';body={name,comment:$('#mCmt').value.trim(),anonymous};
 }else{
  const title=$('#sTitle').value.trim(),text=$('#sBody').value.trim();
  if(!title){msg.textContent='제목을 입력해 주세요.';$('#sTitle').focus();return}
  if(!text){msg.textContent='내용을 입력해 주세요.';$('#sBody').focus();return}
  url='/api/suggestions';body={title,body:text,anonymous};
 }
 btn.disabled=true;
 try{
  await flushMe();
  await api('POST',url,body);
  $('#anon').checked=false;msg.className='msg ok';
  if(kind==='menu'){$('#mName').value='';$('#mCmt').value='';msg.textContent='🎉 메뉴 요청이 등록되었어요! 요청 메뉴 벽에서 확인하세요.'}
  else{$('#sTitle').value='';$('#sBody').value='';msg.textContent='📮 건의사항이 등록되었어요! 게시판에서 확인하세요.'}
 }catch(err){
  msg.className='msg no';
  if(err.status===409&&kind==='menu')dupMessage(msg,err.data.existing);
  else{
   msg.textContent=err.message;
   const f={name:kind==='menu'?'#mName':'#meName',comment:'#mCmt',title:'#sTitle',body:'#sBody'}[err.data.field];
   if(err.data.field==='name'&&/이름과 소속/.test(err.message))focusEl=$('#meName');else if(f)focusEl=$(f);
   if(focusEl)focusEl.focus();
  }
 }finally{btn.disabled=false;refresh(true)}
});

/* ---------- 클릭 ---------- */
document.addEventListener('click',async e=>{
 const tb=e.target.closest('[data-tab]');if(tb){S.tab=tb.dataset.tab;renderTabs();render();return}
 const op=e.target.closest('[data-open]');if(op){const id=op.dataset.open;S.open.has(id)?S.open.delete(id):S.open.add(id);render();return}
 const vb=e.target.closest('[data-vote]');
 if(vb){
  if(S.role!=='staff')return;
  if(!meOk()){toast('추천하려면 위의 이름과 소속 부서를 먼저 입력해 주세요.');$('#meName').focus();return}
  const [kind,id]=vb.dataset.vote.split(':');
  vb.disabled=true;
  try{
   await flushMe();
   await api('POST',kind==='m'?`/api/menus/${id}/vote`:`/api/suggestions/${id}/vote`);
   toast('👍 추천했어요!');
  }catch(err){toast(err.message)}
  finally{await refresh(true)}
  return;
 }
 const ac=e.target.closest('[data-act]');if(!ac||S.role!=='admin')return;
 const [act,id]=ac.dataset.act.split(':');
 const run=async(method,url,body,okMsg)=>{
  ac.disabled=true;
  try{await api(method,url,body);if(okMsg)toast(okMsg);return true}
  catch(err){toast(err.message);return false}
  finally{ac.disabled=false;await refresh(true)}
 };
 if(act==='pick')await run('POST',`/api/admin/menus/${id}/select`,undefined,'🎉 선정 메뉴 벽으로 옮겼어요.');
 else if(act==='rej'){
  const m=S.data&&S.data.menus.pending.find(x=>String(x.id)===id);
  S.rejId=id;$('#ovSub').textContent=`"${m?m.name:''}" 메뉴를 비선정 처리합니다. 사유는 직원에게 공개됩니다.`;
  $('#rejWhy').value='';$('#rejMsg').textContent='';$('#ov').classList.remove('hide');$('#rejWhy').focus();
 }
 else if(act==='back')await run('POST',`/api/admin/menus/${id}/revert`,undefined,'↩ 대기 상태로 되돌렸어요.');
 else if(act==='reply'){
  const txt=(S.drafts[id]??$('#rp-'+CSS.escape(id))?.value??'').trim();
  if(!txt){toast('답변 내용을 입력해 주세요.');return}
  const ok=await run('PUT',`/api/admin/suggestions/${id}/reply`,{reply:txt},'✅ 답변이 등록되었어요. 직원 화면에 곧 반영됩니다.');
  if(ok){delete S.drafts[id];render()}
 }
});
document.addEventListener('input',e=>{const d=e.target.dataset&&e.target.dataset.draft;if(d!=null)S.drafts[d]=e.target.value});

/* ---------- 비선정 모달 ---------- */
function closeOv(){$('#ov').classList.add('hide');S.rejId=null}
$('#rejCancel').addEventListener('click',closeOv);
$('#ov').addEventListener('click',e=>{if(e.target.id==='ov')closeOv()});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&S.rejId)closeOv()});
$('#rejForm').addEventListener('submit',async e=>{
 e.preventDefault();const why=$('#rejWhy').value.trim();
 if(!why){$('#rejMsg').textContent='비선정 사유는 필수입니다.';$('#rejWhy').focus();return}
 const id=S.rejId,btn=e.submitter||$('#rejForm button[type=submit]');btn.disabled=true;
 try{
  await api('POST',`/api/admin/menus/${id}/reject`,{reason:why});
  closeOv();toast('비선정 영역으로 옮겼어요.');
 }catch(err){$('#rejMsg').textContent=err.message}
 finally{btn.disabled=false;refresh(true)}
});

/* ---------- 시작: 서버 세션으로 로그인 상태 복원 ---------- */
(async()=>{
 try{
  const res=await fetch('/api/me',{credentials:'same-origin',headers:{'Accept':'application/json'}});
  if(res.ok){enter(await res.json());return}
  showLogin('');
 }catch(e){
  showLogin('');banner('서버에 연결할 수 없습니다. 서버가 켜져 있는지 확인해 주세요.');
 }
})();
}
