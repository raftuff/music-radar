"use strict";
(async()=> {
// scripts/albums.py writes each page: its navigation, headings and album rows are already in the HTML.
const $=id=>document.getElementById(id);
const pageData=id=>JSON.parse($(id)?.textContent||"null");
const {page,root,year}=document.body.dataset;
const initialParams=new URLSearchParams(location.search);
{
 // Links shared before every list had its own page: ?list=guardian, ?list=genre:… and so on.
 const moved=pageData("movedLists"),id=initialParams.get("list")||"",weekly=id.startsWith("weekly-");
 if(moved&&(weekly||Object.hasOwn(moved,id))){
  const rest=new URLSearchParams(location.search);if(!weekly)rest.delete("list");
  location.replace(root+(weekly?"new/":moved[id])+(String(rest)?"?"+rest:""));
  return;
 }
}
// Both motion treatments are standard; explicit demo modes remain available.
const motionParam=new URLSearchParams(location.search).get("motion");
const motionMode=["reveal","guide","both","none"].includes(motionParam)?motionParam:"both";
const revealEnabled=motionMode==="reveal"||motionMode==="both";
const guideEnabled=motionMode==="guide"||motionMode==="both";
if(motionMode)document.body.dataset.motion=motionMode;
const HOME={id:"home",kind:"home",rows:[]};
const lists=pageData("albumData")?.lists||[HOME];
const current=lists[0], data=current.rows;
// Every week has its own page: /new/2026-12-19/. /new/ shows the newest one.
const weekUrl=id=>root+"new/"+id.replace("weekly-","")+"/";
if(page==="new"){
 const requested=initialParams.get("list");
 if(requested&&requested!==current.id&&[...$("weekList").options].some(o=>o.value===requested)){
  const rest=new URLSearchParams(location.search);rest.delete("list");
  location.replace(weekUrl(requested)+(String(rest)?"?"+rest:""));
  return;
 }
}
const KEY="music-radar-v1";
let records={}, filter="all", media="all", sort="rank", query="", available=true, timer;
function sanitize(value){
 const out=Object.create(null);
 if(!value||typeof value!=="object"||Array.isArray(value))return out;
 const pairs=Object.entries(value).filter(([id])=>/^(apple:[0-9]+|url:[^\s]+)$/.test(id)&&id.length<=2048);
 for(const [id,r] of pairs){if(!r||typeof r!=="object")continue;
  out[id]={heard:r.heard===true,favorite:r.favorite===true,rating:Math.min(5,Math.max(0,Number.isFinite(Number(r.rating))?Math.round(Number(r.rating)):0))};
 }return out;
}
try{const saved=localStorage.getItem(KEY);if(saved)records=sanitize(JSON.parse(saved));}catch{available=false;}
function get(id){return records[id]||{heard:false,favorite:false,rating:0}}
function save(){try{localStorage.setItem(KEY,JSON.stringify(records));available=true;}catch{available=false;}$("storageStatus").textContent=available?"この端末に自動保存":"保存できません（現在の画面のみ）"}
function toast(msg){const el=$("toast");el.textContent=msg;el.classList.add("show");clearTimeout(timer);timer=setTimeout(()=>el.classList.remove("show"),2000)}
function updateSummary(){
 const count=data.filter(a=>get(a.id).heard).length, fav=data.filter(a=>get(a.id).favorite).length,pct=data.length?Math.round(count/data.length*100):0;
 $("heardCount").textContent=count;$("totalCount").textContent="/ "+data.length;$("percent").textContent=pct+"%";$("progressBar").style.width=pct+"%";
 $("progressTrack").setAttribute("aria-valuenow",pct);
 $("remaining").textContent=count===data.length?"全作品を視聴済み！":"あと"+(data.length-count)+"作品";
 $("favCount").textContent="お気に入り "+fav+"件";$("allN").textContent=data.length;$("unheardN").textContent=data.length-count;$("heardN").textContent=count;$("favN").textContent=fav;
 $("storageStatus").textContent=available?"この端末に自動保存":"保存できません（現在の画面のみ）";
}
function visibleAlbums(){
 const q=query.trim().toLocaleLowerCase().normalize("NFKC");
 let a=data.filter(x=>{
  const r=get(x.id);return (filter==="all"||filter==="unheard"&&!r.heard||filter==="heard"&&r.heard||filter==="favorite"&&r.favorite)&&(media==="all"||x.picks.some(p=>(p.publisher==="Pitchfork")===(media==="Pitchfork")))&&(!q||(x.artist+" "+x.album+" "+x.rank+" "+(x.genre||"")+" "+(x.genreLabel||"")+" "+(x.artistInfo||"")+" "+(x.albumInfo||"")+" "+(x.notes?x.notes.artist+" "+x.notes.album:"")+" "+(x.picks||[]).map(p=>p.publisher+" "+p.series+" "+(p.reason||"")).join(" ")).toLocaleLowerCase().normalize("NFKC").includes(q));
 });
 return a.sort((x,y)=>sort==="rank"?x.rank-y.rank:sort==="rating"?get(y.id).rating-get(x.id).rating||x.rank-y.rank:sort==="artist"?x.artist.localeCompare(y.artist,"en",{sensitivity:"base"}):["genre","consensus","library"].includes(current.kind)?(x.publicationCount||0)-(y.publicationCount||0)||x.rank-y.rank:y.rank-x.rank);
}
function e(tag,cls,txt){const node=document.createElement(tag);if(cls)node.className=cls;if(txt!==undefined)node.textContent=txt;return node}
function external(node,a){node.href=a.url;node.target="_blank";node.rel="noopener noreferrer";return node}
function action(name,cls,label,rank){const b=e("button",cls,label);b.type="button";b.dataset.action=name;b.dataset.id=rank;return b}
function updateCard(card,a){
 const r=get(a.id);card.dataset.heard=String(r.heard);
 const mark=card.querySelector(".mark");mark.textContent=r.heard?"✓ 聴いた":"□ 聴いた";mark.setAttribute("aria-pressed",String(r.heard));mark.setAttribute("aria-label",a.album+(r.heard?" を未聴に戻す":" を視聴済みにする"));
 const fav=card.querySelector(".favorite");fav.textContent=r.favorite?"♥":"♡";fav.setAttribute("aria-pressed",String(r.favorite));fav.setAttribute("aria-label",a.album+(r.favorite?" のお気に入りを解除":" をお気に入りに追加"));
 card.querySelectorAll(".star").forEach(s=>{const i=+s.dataset.value;s.classList.toggle("on",i<=r.rating);s.textContent=i<=r.rating?"★":"☆";s.setAttribute("aria-pressed",String(i===r.rating))});
 card.querySelector(".rated-label").textContent=r.rating?r.rating+"/5":"未評価";card.querySelector(".clear").hidden=!r.rating;
}
// a.covers: the publication's artwork first, then the same release's artwork from other lists.
function attachArtwork(cover,a,position){
 const img=e("img"),placeholder=e("div","placeholder","読み込み中");
 placeholder.setAttribute("aria-hidden","true");
 img.loading=position<6?"eager":"lazy";
 img.decoding=position<6?"auto":"async";
 img.fetchPriority=position<2?"high":"auto";
 img.alt=a.artist+" – "+a.album+" のジャケット";
 img.referrerPolicy="no-referrer";
 // Apple's API returns 100px thumbnails; try a larger rendition of the same image first.
 const sources=[...new Set(a.covers.flatMap(u=>{const large=u.replace(/\/(?:60|100)x(?:60|100)bb\.(jpg|png)$/,"/600x600bb.$1");return large===u?[u]:[large,u]}))];
 let next=0;
 function tryNext(){
  if(next>=sources.length){
   cover.classList.remove("loading");cover.classList.add("failed");
   placeholder.textContent="画像なし";return;
  }
  img.src=sources[next++];
 }
 img.addEventListener("load",()=>{cover.classList.remove("loading","failed")});
 img.addEventListener("error",tryNext);
 cover.append(img,placeholder);cover.classList.add("loading");
 tryNext();
}
// The artist and album notes are open on wide screens and folded on phones, until the visitor chooses.
const notesOpen=new Map();
function makeNotes(a){
 const box=e("details","notes");box.open=notesOpen.get(a.id)??matchMedia("(min-width:621px)").matches;
 box.append(e("summary","","アーティスト・作品について"));
 for(const [key,label] of [["artist","アーティスト"],["album","作品"]])if(a.notes[key]){const p=e("p");p.append(e("span","editorial-label",label),document.createTextNode(a.notes[key]));box.append(p)}
 if(a.notes.sources.length){const p=e("p","note-sources","参照先：");a.notes.sources.forEach((s,i)=>p.append(i?"、":"",external(e("a","",s.name),s)));box.append(p)}
 box.querySelector("summary").addEventListener("click",()=>notesOpen.set(a.id,!box.open));
 return box;
}
// The cards written into the page carry the addresses that the top page links to.
const anchors=new Map([...$("albums").children].map((card,i)=>[data[i]?.id,card.id]));
function makeCard(a,position){
 const card=e("article","album");card.dataset.id=a.id;card.id=anchors.get(a.id)||"";
 const cover=external(e("a","cover"),a);cover.setAttribute("aria-label",a.album+" を"+a.service+"で聴く");
 attachArtwork(cover,a,position);
 const info=e("div","album-body"),kicker=e("div","album-kicker");
 if(current.kind==="annual"&&current.ranked!==false)kicker.append(e("span","album-rank",a.rank+"位"));else if(current.picks){const count=new Set(a.picks.map(p=>p.publisher)).size;if(count>1)kicker.append(e("span","album-rank",count+"媒体"))}else if(current.kind==="weekly")kicker.append(e("span","album-rank","NEW"));else if(["consensus","genre","library"].includes(current.kind)&&a.publicationCount>0)kicker.append(e("span","album-rank",a.publicationCount+"媒体"));
 kicker.append(e("p","artist",a.artist));info.append(kicker);
 const h=e("h2","album-title");h.append(external(e("a","",a.album),a));info.append(h);
 const tags=e("div","album-tags");if(a.genre&&a.genre!=="未分類")tags.append(e("span","genre-tag",a.genreLabel));if(tags.childNodes.length)info.append(tags);
 if(a.releaseDate||a.releaseNote){const p=e("p","release");if(a.releaseDate)p.append(e("span","release-date","発売 "+a.releaseDate.replaceAll("-",".")));if(a.releaseNote)p.append(e("span","release-note",a.releaseNote));info.append(p)}
 // On weekly pages the reasons, buttons and notes sit below the cover on phones, across the whole card.
 const story=current.picks?e("div","album-story"):info;
 if(a.picks){const ul=e("ul","picks");ul.setAttribute("aria-label","選出した媒体");for(const p of a.picks){const li=e("li"),link=external(e("a"),p);link.append(e("strong","",p.publisher),e("span","",p.series));li.append(link);if(p.reason){const why=e("p","reason");if(p.reasonFrom)why.append(e("strong","",p.reasonFrom+"："));why.append(p.reason);li.append(why)}ul.append(li)}story.append(ul)}
 if(a.artistInfo||a.albumInfo){const editor=e("div","editorial");if(a.artistInfo){const p=e("p");p.append(e("span","editorial-label","人物"),document.createTextNode(a.artistInfo));editor.append(p)}if(a.albumInfo){const p=e("p");p.append(e("span","editorial-label","作品"),document.createTextNode(a.albumInfo));editor.append(p)}if(a.noteSource){const source=external(e("a","note-source","紹介の参照先"),{url:a.noteSource});editor.append(source)}info.append(editor)}
 if((["consensus","genre","library"].includes(current.kind))&&a.publishers?.length)info.append(e("p","publication-list",a.publishers.join(" · ")));
 const actions=e("div","actions");const link=external(e("a","listen"),a);link.append(e("span","note","♫"),document.createTextNode(a.service));const mark=action("heard","mark","",a.id),fav=action("favorite","favorite","",a.id);actions.append(link,mark,fav);story.append(actions);if(a.searchUrl||a.alternateUrl){const secondary=e("div","secondary-links");if(a.searchUrl)secondary.append(external(e("a","","Apple Musicで検索"),{url:a.searchUrl}));if(a.alternateUrl)secondary.append(external(e("a","","別の配信・販売先"),{url:a.alternateUrl}));story.append(secondary);}
 const rating=e("div","rating");rating.setAttribute("role","group");rating.setAttribute("aria-label",a.album+" の評価");
 for(let i=1;i<=5;i++){const b=action("rate","star","☆",a.id);b.dataset.value=i;b.setAttribute("aria-label",i+" / 5");rating.append(b)}
 const rated=e("span","rated-label");const clear=action("clear","clear","解除",a.id);clear.setAttribute("aria-label","この作品の評価を解除");rating.append(rated,clear);story.append(rating);if(a.notes)story.append(makeNotes(a));
 card.append(cover,info);if(story!==info)card.append(story);updateCard(card,a);return card
}
// Reveal only on entry, never hide content while waiting for the observer.
const motionSeen=new Set();
const motionObserver=revealEnabled&&typeof IntersectionObserver==="function"?
 new IntersectionObserver(entries=>{
  for(const entry of entries){
   if(!entry.isIntersecting)continue;
   const card=entry.target;motionObserver.unobserve(card);if(!card.isConnected)continue;
   const key=current.id+"|"+card.dataset.id;
   if(motionSeen.has(key))continue;
   motionSeen.add(key);
   if(!listeningReturn&&!matchMedia("(prefers-reduced-motion: reduce)").matches)card.classList.add("motion-enter");
  }
 },{threshold:0.04}):null;
function observeMotionCards(){
 if(!motionObserver)return;
 motionObserver.disconnect();
 for(const card of $("albums").children){
  const key=current.id+"|"+card.dataset.id;
  if(!motionSeen.has(key))motionObserver.observe(card);
 }
}
function guideTarget(){return current.kind==="home"?null:$("albums").firstElementChild}
function updateScrollGuide(){
 if(!guideEnabled)return;
 const guide=$("scrollGuide"),target=guideTarget();
 const viewport=window.visualViewport?.height||window.innerHeight;
 const canGuide=target&&$("mobileNav").hidden&&!$("mobileMenu").open&&
  target.getBoundingClientRect().top>viewport-70;
 guide.hidden=!canGuide;
}
function render(){
 if(current.kind==="home")return;
 const visible=visibleAlbums();$("albums").replaceChildren(...visible.map(makeCard));$("resultCount").textContent=visible.length+"作品";$("empty").hidden=visible.length!==0;updateSummary();observeMotionCards();queueMobileNav();
}
function setFilter(v){filter=v;document.querySelectorAll("[data-filter]").forEach(btn=>{btn.classList.toggle("active",btn.dataset.filter===filter);btn.setAttribute("aria-pressed",String(btn.dataset.filter===filter))});render();}
function markMedia(){document.querySelectorAll("[data-media]").forEach(btn=>{btn.classList.toggle("active",btn.dataset.media===media);btn.setAttribute("aria-pressed",String(btn.dataset.media===media))})}
function setMedia(v){media=v;markMedia();render()}
document.querySelectorAll("[data-media]").forEach(btn=>btn.addEventListener("click",()=>setMedia(btn.dataset.media)));
document.querySelectorAll("[data-filter]").forEach(btn=>btn.addEventListener("click",()=>setFilter(btn.dataset.filter)));
$("search").addEventListener("input",ev=>{query=ev.currentTarget.value;render()});
$("sort").addEventListener("change",ev=>{sort=ev.currentTarget.value;render()});
$("resetFilter").addEventListener("click",()=>{query="";$("search").value="";media="all";markMedia();setFilter("all")});
$("albums").addEventListener("click",ev=>{
 const btn=ev.target.closest("button[data-action]");if(!btn)return;const id=btn.dataset.id,a=data.find(x=>x.id===id);if(!a)return;const r={...get(id)};
 if(btn.dataset.action==="heard")r.heard=!r.heard;
 if(btn.dataset.action==="favorite")r.favorite=!r.favorite;
 if(btn.dataset.action==="rate"){r.rating=+btn.dataset.value;r.heard=true;}
 if(btn.dataset.action==="clear")r.rating=0;
 records[id]=r;save();
 if(filter!=="all"||sort==="rating"){render()}else{updateCard(btn.closest(".album"),a);updateSummary();}
});
$("share").addEventListener("click",async()=>{
 closeMobileMenu();
 const link=page==="new"?new URL(weekUrl(current.id),location.href).href:location.origin+location.pathname;try{
  if(navigator.share){await navigator.share({title:document.title,url:link});return}
  if(navigator.clipboard?.writeText){await navigator.clipboard.writeText(link);toast("共有URLをコピーしました");return}
 }catch(err){if(err?.name==="AbortError")return}
 const copy=e("input");copy.value=link;copy.style.position="fixed";copy.style.opacity="0";document.body.append(copy);copy.select();const ok=document.execCommand("copy");copy.remove();if(ok)toast("共有URLをコピーしました");else prompt("共有URL",link);
});
$("export").addEventListener("click",()=>{const url=URL.createObjectURL(new Blob([JSON.stringify({version:2,list:"album-explorer",records},null,2)],{type:"application/json"}));const a=e("a");a.href=url;a.download="music-radar-records.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);toast("記録を書き出しました")});
$("import").addEventListener("change",async ev=>{const f=ev.target.files[0];if(!f)return;try{const payload=JSON.parse(await f.text());if(payload.version!==2||payload.list!=="album-explorer"||typeof payload.records!=="object"||payload.records===null)throw Error("Invalid backup");if(!confirm("バックアップの記録で現在の記録を置き換えますか？"))return;records=sanitize(payload.records);save();render();toast("記録を読み込みました")}catch{toast("このリストのバックアップではありません")}finally{ev.target.value=""}});
// Save the exact listening context in this history entry, not in a shared URL
// or the listening-record store. Fresh visits and shared links still start normally.
const RETURN_KEY="albumExplorerListeningReturn";
const RETURN_MAX_AGE=7*24*60*60*1000;
const readReturn=()=>{
 try{
  const saved=history.state?.[RETURN_KEY];
  if(!saved||typeof saved.list!=="string"||typeof saved.id!=="string"||
     !Number.isFinite(saved.y)||!Number.isFinite(saved.offset)||
     !Number.isFinite(saved.savedAt)||Date.now()-saved.savedAt>RETURN_MAX_AGE||
     !["all","unheard","heard","favorite"].includes(saved.filter)||
     !["rank","countdown","rating","artist"].includes(saved.sort)||typeof saved.query!=="string"||
     !["all","Pitchfork","others",undefined].includes(saved.media))return null;
  return saved;
 }catch{return null}
};
let listeningReturn=readReturn();
let returnFrame=0;
function writeReturn(value){
 try{
  const state={...(history.state||{})};
  if(value)state[RETURN_KEY]=value;else delete state[RETURN_KEY];
  history.replaceState(state,"",location.href);
  if("scrollRestoration" in history)history.scrollRestoration=value?"manual":"auto";
 }catch{}
}
function clearReturn(){
 if(!listeningReturn)return;
 listeningReturn=null;writeReturn(null);
 if(returnFrame)cancelAnimationFrame(returnFrame);returnFrame=0;
}
function saveListeningReturn(ev){
 const link=ev.target.closest(".cover, .album-title a, .listen, .secondary-links a, .picks a, .notes a");
 if(!link||!link.closest(".album")||current.kind==="home")return;
 const card=link.closest(".album");
 listeningReturn={list:current.id,id:card.dataset.id,y:window.scrollY,offset:card.getBoundingClientRect().top,
  filter,media,sort,query,savedAt:Date.now()};
 writeReturn(listeningReturn);
}
function restoreListeningPosition(){
 const state=listeningReturn;
 if(!state||state.list!==current.id||state.filter!==filter||(state.media||"all")!==media||state.sort!==sort||state.query!==query)return;
 const card=[...$("albums").children].find(a=>a.dataset.id===state.id);
 const top=card?window.scrollY+card.getBoundingClientRect().top-state.offset:state.y;
 if(Math.abs(window.scrollY-top)>1)window.scrollTo({top:Math.max(0,top),behavior:"instant"});
 queueMobileNav();
}
function queueListeningRestore(){
 if(!listeningReturn||returnFrame||document.hidden)return;
 returnFrame=requestAnimationFrame(()=>{returnFrame=0;restoreListeningPosition()});
}
// Do not fight the visitor's next intentional scroll or navigation.
for(const type of ["pointerdown","touchstart","wheel","keydown"]){
 window.addEventListener(type,clearReturn,{capture:true,passive:true});
}
$("albums").addEventListener("click",saveListeningReturn,{capture:true});
$("albums").addEventListener("auxclick",ev=>{if(ev.button===1)saveListeningReturn(ev)},{capture:true});
window.addEventListener("pageshow",queueListeningRestore);
document.addEventListener("visibilitychange",()=>{if(!document.hidden)queueListeningRestore()});
if(document.fonts?.ready)document.fonts.ready.then(queueListeningRestore);
function restoreListeningControls(){
 if(!listeningReturn||listeningReturn.list!==current.id){clearReturn();return false}
 const state=listeningReturn;filter=state.filter;media=state.media&&current.picks?state.media:"all";sort=state.sort;query=state.query;markMedia();
 $("search").value=query;
 document.querySelectorAll("[data-filter]").forEach(btn=>{
  btn.classList.toggle("active",btn.dataset.filter===filter);
  btn.setAttribute("aria-pressed",String(btn.dataset.filter===filter));
 });
 if("scrollRestoration" in history)history.scrollRestoration="manual";
 return true;
}
// Beside the order the field is too narrow on phones for the full hint.
{
 const field=$("search"),full=field.placeholder,narrow=matchMedia("(max-width: 540px)");
 const hint=()=>{field.placeholder=narrow.matches?"作品を検索":full};
 hint();narrow.addEventListener("change",hint);
}
function showSort(){
 if(current.kind==="home")return;
 const ranked=current.kind==="annual"&&current.ranked!==false,crossMedia=["genre","library","consensus"].includes(current.kind);
 const ranks=data.map(a=>a.rank),first=Math.min(...ranks),last=Math.max(...ranks);
 $("sort").options[0].textContent=ranked?first+"位 → "+last+"位":crossMedia?"選出媒体数が多い順":"掲載順";
 $("sort").options[1].textContent=ranked?last+"位 → "+first+"位":crossMedia?"選出媒体数が少ない順":"逆順";
 $("sort").value=sort;
}
// On the year's own page: switches the chooser and what the heading says about it.
// The address remembers the choice, so that Back returns to it.
function showPanel(axis){
 for(const name of ["media","genre"])$(name+"Panel").hidden=name!==axis;
 document.querySelectorAll("[data-axis]").forEach(b=>{
  b.setAttribute("aria-pressed",String(b.dataset.axis===axis));
  if(b.dataset.axis!==axis)return;
  $("heroSubtitle").textContent=b.dataset.subtitle;$("heroDescription").textContent=b.dataset.summary;$("mediaDescription").textContent=b.dataset.text;
 });
 history.replaceState(history.state,"",location.pathname+location.search+(axis==="media"?"":"#"+axis));
}
// Mobile shortcuts navigate to the original controls; no duplicate lists or state.
const mobileViewport=matchMedia("(max-width: 760px)"),mobileMenu=$("mobileMenu"),mobileMenuButton=$("mobileMenuButton"),headerMenuButton=$("headerMenuButton");
const LIST_BAR_SPACE=44;
const scrollBehavior=()=>matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth";
function jumpToPanel(id){
 const target=$(id);if(!target||target.hidden)return;target.focus({preventScroll:true});
 // The sticky hero is confined to this region; avoid placing chooser content behind it.
 const offset=$("browseRegion").contains(target)?$("browseHeading").getBoundingClientRect().height+8:id==="albumControls"?8:LIST_BAR_SPACE+8;
 window.scrollTo({top:Math.max(0,window.scrollY+target.getBoundingClientRect().top-offset),behavior:scrollBehavior()});
}
// The compact bar says where the visitor is; the dock below says where to go.
// It appears only after the list heading and its controls have scrolled away.
const BAR_FILTERS={unheard:"未聴",heard:"聴いた",favorite:"お気に入り"};
function updateListBar(){
 $("listBar").hidden=current.kind==="home"||$("albumControls").getBoundingClientRect().bottom>0;
 $("barList").textContent=$("activeList").textContent;
 const narrowed=[{Pitchfork:"Pitchfork",others:"その他のメディア"}[media],BAR_FILTERS[filter],query.trim()&&"検索中"].filter(Boolean).join("・");
 $("barCount").textContent=(narrowed?narrowed+" ":"")+$("resultCount").textContent;
}
$("scrollGuide").addEventListener("click",()=>{
 const target=guideTarget();if(!target)return;
 window.scrollTo({top:Math.max(0,window.scrollY+target.getBoundingClientRect().top-LIST_BAR_SPACE-8),behavior:scrollBehavior()});
});
$("barTop").addEventListener("click",()=>window.scrollTo({top:0,behavior:scrollBehavior()}));
let mobileNavFrame=0;
function updateMobileNav(){
 mobileNavFrame=0;
 // Dock replaces the sticky browse heading only after entering the album list.
 const listActive=current.kind!=="home"&&$("browseRegion").getBoundingClientRect().bottom<=8;
 $("mobileNav").hidden=!listActive;updateListBar();updateScrollGuide();
 for(const [id,active] of [["mobileMedia",current.kind==="annual"],["mobileGenre",current.kind==="genre"]]){
  const button=$(id);button.dataset.active=String(active);button.setAttribute("aria-pressed",String(active));
 }
}
function queueMobileNav(){if(!mobileNavFrame)mobileNavFrame=requestAnimationFrame(updateMobileNav)}
// Every way to browse starts from the year's page, with no list chosen.
function openBrowseAxis(axis){
 if(current.kind!=="home"){location.href=root+year+"/#"+axis;return;}
 showPanel(axis);window.scrollTo({top:0,behavior:scrollBehavior()});
}
// Coming from a cover on the top page: show that album and mark it for a moment.
function showAlbum(card){
 history.replaceState(history.state,"",location.pathname+location.search);
 let moved=false;const place=()=>{if(!moved&&card.isConnected)card.scrollIntoView({behavior:"instant",block:"start"})};
 for(const type of ["pointerdown","touchstart","wheel","keydown"])window.addEventListener(type,()=>{moved=true},{once:true,capture:true,passive:true});
 card.tabIndex=-1;card.classList.add("arrived");card.focus({preventScroll:true});setTimeout(()=>card.classList.remove("arrived"),2500);
 requestAnimationFrame(place);document.fonts?.ready.then(place);
 if(document.readyState!=="complete")window.addEventListener("load",()=>setTimeout(place),{once:true});
}
function setMenuExpanded(expanded){for(const b of [mobileMenuButton,headerMenuButton])b.setAttribute("aria-expanded",String(expanded))}
function closeMobileMenu(){if(mobileMenu.open)mobileMenu.close();setMenuExpanded(false)}
function toggleMenu(){if(!mobileMenu.open){mobileMenu.showModal();setMenuExpanded(true)}else closeMobileMenu();queueMobileNav()}
$("mobileMedia").addEventListener("click",()=>{closeMobileMenu();openBrowseAxis("media")});
$("mobileGenre").addEventListener("click",()=>{closeMobileMenu();openBrowseAxis("genre")});
mobileMenuButton.addEventListener("click",toggleMenu);headerMenuButton.addEventListener("click",toggleMenu);
$("mobileMenuClose").addEventListener("click",closeMobileMenu);
mobileMenu.addEventListener("close",()=>{setMenuExpanded(false);queueMobileNav()});
mobileMenu.addEventListener("click",ev=>{if(ev.target===mobileMenu){const r=mobileMenu.getBoundingClientRect();if(ev.clientX<r.left||ev.clientX>r.right||ev.clientY<r.top||ev.clientY>r.bottom)closeMobileMenu()}});
mobileMenu.addEventListener("click",ev=>{const b=ev.target.closest("[data-mobile-action]");if(!b)return;const action=b.dataset.mobileAction;closeMobileMenu();
 if(action==="filters"){if(current.kind==="home")location.href=root+year+"/albums/#albumControls";else jumpToPanel("albumControls")}
 else if(action==="genre")openBrowseAxis("genre");
 else if(action==="top")window.scrollTo({top:0,behavior:scrollBehavior()});
 else if(action==="backup")openRecords();
});
function openRecords(){$("recordHelp").open=true;jumpToPanel("recordHelp")}
// The link in every page's footer; on this very page it only changes the hash.
function followRecordsLink(){
 if(location.hash!=="#recordHelp")return false;
 history.replaceState(history.state,"",location.pathname+location.search);
 requestAnimationFrame(openRecords);return true;
}
window.addEventListener("hashchange",followRecordsLink);
window.addEventListener("scroll",queueMobileNav,{passive:true});
window.addEventListener("resize",queueMobileNav,{passive:true});
if(typeof ResizeObserver==="function"){
 new ResizeObserver(()=>{
  document.documentElement.style.setProperty("--browse-heading-height",$("browseHeading").getBoundingClientRect().height+"px");
  queueMobileNav();
 }).observe($("browseHeading"));
 new ResizeObserver(queueMobileNav).observe($("browseRegion"));
}
$("weekList").addEventListener("change",ev=>{location.href=weekUrl(ev.target.value)});
// Browsers may restore an old choice when returning to a page.
if(page==="new")window.addEventListener("pageshow",()=>{$("weekList").value=current.id});
document.querySelectorAll("[data-axis]").forEach(b=>b.addEventListener("click",()=>openBrowseAxis(b.dataset.axis)));
// Font comparison is opt-in, and never changes the normal site's typography.
if(initialParams.get("font-test")==="1"){
 const choice=$("fontChoice"), allowed=new Set([...choice.options].map(o=>o.value));
 const apply=variant=>{if(!allowed.has(variant))variant="current";choice.value=variant;if(variant==="current")delete document.body.dataset.fontVariant;else document.body.dataset.fontVariant=variant};
 apply(initialParams.get("font")||"current");$("fontTest").hidden=false;
 choice.addEventListener("change",()=>{apply(choice.value);const url=new URL(location.href);if(choice.value==="current")url.searchParams.delete("font");else url.searchParams.set("font",choice.value);history.replaceState(null,"",url)});
 $("fontTestExit").addEventListener("click",ev=>{ev.preventDefault();const url=new URL(location.href);url.searchParams.delete("font-test");url.searchParams.delete("font");location.href=url.href});
}
const returning=restoreListeningControls();
showSort();render();queueMobileNav();
const panel=location.hash.slice(1);
if(followRecordsLink()){}
else if(returning)queueListeningRestore();
else if(current.kind==="home"&&["media","genre","mediaPanel","genrePanel"].includes(panel)){
 // Arriving from another page: the heading says what was chosen, so stay at the top.
 // #genre names no element, so the browser does not scroll. Links shared before used #genrePanel, which it does scroll to.
 showPanel(panel.replace("Panel",""));
 if(panel.endsWith("Panel"))window.addEventListener("load",()=>setTimeout(()=>window.scrollTo({top:0,behavior:"instant"})));
}
else if(panel.startsWith("album-")&&$(panel)?.matches(".album"))showAlbum($(panel));
else if(panel==="albumControls"){
 history.replaceState(history.state,"",location.pathname+location.search);
 requestAnimationFrame(()=>jumpToPanel(panel));
}
})().catch(err=>{
 console.error(err);
 const notice=document.createElement("p");
 notice.setAttribute("role","alert");
 notice.textContent="作品データを読み込めませんでした。再読み込みしてください（ローカルではHTTPサーバーで開いてください）。";
 document.querySelector("main").prepend(notice);
});
