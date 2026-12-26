"use strict";
(async()=> {
// The top page and year pages show annual lists; /new/ shows weekly releases.
const {page,root,year,years,catalog:catalogURL}=document.body.dataset;
if(page==="top"){
 // Links shared before the site had year pages: /?list=guardian and so on.
 const params=new URLSearchParams(location.search),id=params.get("list")||"";
 if(id&&id!=="home"||params.get("font-test")==="1"){
  const suffix=/-(20\d\d)$/.exec(id)?.[1];
  // Lists without a year in their ID (including genres) are from 2026, whatever year the top page shows.
  location.replace(root+(id.startsWith("weekly-")?"new":!id?year:years.split(" ").includes(suffix)?suffix:"2026")+"/"+location.search);
  return;
 }
}
const response=await fetch(catalogURL);
if(!response.ok)throw Error("アルバムデータの取得に失敗しました");
const catalog=await response.json();
if(!Array.isArray(catalog.lists)||!catalog.lists.length)throw Error("アルバムデータの形式が正しくありません");
// Both motion treatments are standard; explicit demo modes remain available.
const motionParam=new URLSearchParams(location.search).get("motion");
const motionMode=["reveal","guide","both","none"].includes(motionParam)?motionParam:"both";
const revealEnabled=motionMode==="reveal"||motionMode==="both";
const guideEnabled=motionMode==="guide"||motionMode==="both";
if(motionMode)document.body.dataset.motion=motionMode;
const lists=catalog.lists.slice();
// The same rows from lists on other pages: only for artwork and Apple Music links.
const extra=catalog.extra||[];
const baseId=l=>l.id.replace(/-20\d\d$/,"");
const overall=page==="new"?lists.slice().sort((a,b)=>b.id.localeCompare(a.id))[0]:lists.find(l=>baseId(l)==="overall")||lists.find(l=>l.kind==="annual");
let data=overall.rows, current=overall;
const editorial=catalog.editorial||{}, media=catalog.media||{};
// Keep canonical genre keys for grouping, shared URLs, and existing weekly data.
// Translate only the presentation layer; both languages remain searchable.
const genreLabels=Object.freeze({
 "ヒップホップ":"Hip-Hop","ロック／インディー":"Rock / Indie","エレクトロニック":"Electronic",
 "実験音楽":"Experimental","ポップ":"Pop","アンビエント／ドローン":"Ambient / Drone",
 "R&B／ソウル":"R&B / Soul","フォーク／SSW":"Folk / Singer-Songwriter","ジャズ":"Jazz",
 "ラテン／ワールド":"Latin / World","メタル／ハードコア":"Metal / Hardcore",
 "現代音楽／クラシック":"Contemporary / Classical","カントリー／ブルーグラス":"Country / Bluegrass",
 "サウンドトラック":"Soundtrack","フィールド録音":"Field Recordings","未分類":"Unclassified",
 "総合":"Overall","ロック":"Rock","ラップ":"Rap","アンビエント":"Ambient"
});
const genreLabel=genre=>genreLabels[genre]||genre;
// Prefer a verified direct Apple Music release for the same stable work ID,
 // including when an older weekly entry still points to an alternative service.
const appleById=new Map([...lists.flatMap(l=>l.rows),...extra].filter(a=>a.service==="Apple Music").map(a=>[a.id,a.url]));
const preferredListen=a=>{const apple=appleById.get(a.id);return apple&&a.service!=="Apple Music"?{...a,url:apple,service:"Apple Music",alternateUrl:a.url,searchUrl:undefined}:a};
const metadata=input=>{const a=preferredListen(input);return {...a,genre:editorial[a.id]?.genre||a.genre||"未分類",artistInfo:editorial[a.id]?.artistInfo||a.artistInfo||"",albumInfo:editorial[a.id]?.albumInfo||a.albumInfo||"",noteSource:editorial[a.id]?.sourceUrl||a.noteSource||(a.albumInfo?current.sourceUrl||"":"")}};
const allRows=(annualOnly=false)=>{const map=new Map();for(const a of lists.filter(l=>!annualOnly||l.kind==="annual").flatMap(l=>l.rows)){const old=map.get(a.id);if(!old||(!old.cover&&a.cover)||(old.service!=="Apple Music"&&a.service==="Apple Music"))map.set(a.id,a)}return [...map.values()].map(metadata)};
// Count each publication at most once, even when its genre lists overlap.
const annualRows=()=>{const entries=new Map(),canonical=new Map(allRows(true).map(a=>[a.id,a]));
 for(const l of lists.filter(l=>l.kind==="annual"))for(const a of l.rows){
  if(!entries.has(a.id))entries.set(a.id,new Set());entries.get(a.id).add(l.publisher||"Pitchfork");
 }
 const rows=[...entries].map(([id,p])=>({...canonical.get(id),publicationCount:p.size,publishers:[...p].sort((a,b)=>a.localeCompare(b,"en"))}));
 return rows.sort((a,b)=>b.publicationCount-a.publicationCount||a.artist.localeCompare(b.artist,"en",{sensitivity:"base"})||a.album.localeCompare(b.album,"en"));
};
const rankRows=rows=>rows.map((a,i)=>({...a,rank:i+1}));
const libraryRows=()=>{
 const annual=annualRows(), ids=new Set(annual.map(a=>a.id));
 return rankRows([...annual,...allRows().filter(a=>!ids.has(a.id)).sort((a,b)=>a.artist.localeCompare(b.artist,"en",{sensitivity:"base"})||a.album.localeCompare(b.album,"en")).map(a=>({...a,publicationCount:0,publishers:[]}))]);
};
const consensusRows=()=>rankRows(annualRows().filter(a=>a.publicationCount>=2));
const genreGroups=()=>{const groups=new Map();for(const a of annualRows()){if(!groups.has(a.genre))groups.set(a.genre,[]);groups.get(a.genre).push(a)}return [...groups].sort((a,b)=>a[0]==="未分類"?1:b[0]==="未分類"?-1:b[1].length-a[1].length||a[0].localeCompare(b[0],"ja"))};
const $=id=>document.getElementById(id);
const publisherOf=l=>l.publisher||"Pitchfork";
const annualLists=()=>lists.filter(l=>l.kind==="annual");
const weeklyLists=()=>lists.filter(l=>l.kind==="weekly").sort((a,b)=>b.id.localeCompare(a.id));
const forPublisher=p=>annualLists().filter(l=>publisherOf(l)===p);
// Editorial orientation, not media ownership, circulation or company size.
const mediaGroups=[
 {id:"general",label:"GENERAL｜総合音楽メディア",members:["Pitchfork","Rolling Stone","The Guardian","Billboard","NME","NPR Music"]},
 {id:"discovery",label:"DISCOVERY｜インディー・発掘系",members:["Stereogum","Bandcamp Daily","Boomkat"]},
 {id:"specialist",label:"SPECIALIST｜ジャンル特化型",members:["Resident Advisor","The Wire","A Closer Listen","Complex","HotNewHipHop"]},
 {id:"other",label:"OTHER｜その他の媒体",members:[]}
];
const mediaGroupOf=p=>mediaGroups.find(g=>g.members.includes(p))||mediaGroups.at(-1);
const publicationLabel=l=>genreLabel(l.publisher?l.label.replace(l.publisher+" · ","").replace(l.publisher,"総合"):l.label);
const genreSourceIds={"ヒップホップ":["rap","complex-rap","hotnewhiphop"],"アンビエント／ドローン":["bandcamp-ambient"],"エレクトロニック":["electronic","resident-advisor"],"ロック／インディー":["rock"],"ポップ":["pop"]};
let lastMedia=overall.id,lastGenre="",lastLibrary="library";
// The first visit opens the media chooser without preselecting a publication.
let homeAxis="media";
const KEY="music-radar-v1";
let records={}, filter="all", sort="rank", query="", available=true, timer;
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
  const r=get(x.id);return (filter==="all"||filter==="unheard"&&!r.heard||filter==="heard"&&r.heard||filter==="favorite"&&r.favorite)&&(!q||(x.artist+" "+x.album+" "+x.rank+" "+(x.genre||"")+" "+(genreLabel(x.genre)||"")+" "+(x.artistInfo||"")+" "+(x.albumInfo||"")).toLocaleLowerCase().normalize("NFKC").includes(q));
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
// Same release ID only: preserve the publication's original artwork and
// use known artwork URLs from other lists if the primary host fails.
function artworkIndex(){
 const index=new Map();
 for(const row of [...lists.flatMap(l=>l.rows),...extra]){
  for(const url of [row.cover,row.itunesCover]){if(typeof url!=="string"||!url.startsWith("https://"))continue;
  if(!index.has(row.id))index.set(row.id,new Set());
  index.get(row.id).add(url);}
 }
 return index;
}
function attachArtwork(cover,a,position,artworks){
 const img=e("img"),placeholder=e("div","placeholder","読み込み中");
 placeholder.setAttribute("aria-hidden","true");
 img.loading=position<6?"eager":"lazy";
 img.decoding=position<6?"auto":"async";
 img.fetchPriority=position<2?"high":"auto";
 img.alt=a.artist+" – "+a.album+" のジャケット";
 img.referrerPolicy="no-referrer";
 // Apple's API returns 100px thumbnails; try a larger rendition of the same image first.
 const candidates=[a.cover,a.itunesCover,...(artworks.get(a.id)||[])].filter(u=>typeof u==="string"&&u.startsWith("https://"));
 const sources=[...new Set(candidates.flatMap(u=>{const large=u.replace(/\/(?:60|100)x(?:60|100)bb\.(jpg|png)$/,"/600x600bb.$1");return large===u?[u]:[large,u]}))];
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
function makeCard(a,position,artworks){
 const card=e("article","album");card.dataset.id=a.id;
 const cover=external(e("a","cover"),a);cover.setAttribute("aria-label",a.album+" を"+a.service+"で聴く");
 attachArtwork(cover,a,position,artworks);
 const info=e("div","album-body"),kicker=e("div","album-kicker");
 if(current.kind==="annual"&&current.ranked!==false)kicker.append(e("span","album-rank",a.rank+"位"));else if(current.kind==="weekly")kicker.append(e("span","album-rank","NEW"));else if(["consensus","genre","library"].includes(current.kind)&&a.publicationCount>0)kicker.append(e("span","album-rank",a.publicationCount+"媒体"));
 kicker.append(e("p","artist",a.artist));info.append(kicker);
 const h=e("h2","album-title");h.append(external(e("a","",a.album),a));info.append(h);
 const tags=e("div","album-tags");if(a.genre&&a.genre!=="未分類")tags.append(e("span","genre-tag",genreLabel(a.genre)));if(tags.childNodes.length)info.append(tags);
 if(a.artistInfo||a.albumInfo){const editor=e("div","editorial");if(a.artistInfo){const p=e("p");p.append(e("span","editorial-label","人物"),document.createTextNode(a.artistInfo));editor.append(p)}if(a.albumInfo){const p=e("p");p.append(e("span","editorial-label","作品"),document.createTextNode(a.albumInfo));editor.append(p)}if(a.noteSource){const source=external(e("a","note-source","紹介の参照先"),{url:a.noteSource});editor.append(source)}info.append(editor)}
 if((["consensus","genre","library"].includes(current.kind))&&a.publishers?.length)info.append(e("p","publication-list",a.publishers.join(" · ")));
 const actions=e("div","actions");const link=external(e("a","listen"),a);link.append(e("span","note","♫"),document.createTextNode(a.service));const mark=action("heard","mark","",a.id),fav=action("favorite","favorite","",a.id);actions.append(link,mark,fav);info.append(actions);if(a.searchUrl||a.alternateUrl){const secondary=e("div","secondary-links");if(a.searchUrl)secondary.append(external(e("a","","Apple Musicで検索"),{url:a.searchUrl}));if(a.alternateUrl)secondary.append(external(e("a","","別の配信・販売先"),{url:a.alternateUrl}));info.append(secondary);}
 const rating=e("div","rating");rating.setAttribute("role","group");rating.setAttribute("aria-label",a.album+" の評価");
 for(let i=1;i<=5;i++){const b=action("rate","star","☆",a.id);b.dataset.value=i;b.setAttribute("aria-label",i+" / 5");rating.append(b)}
 const rated=e("span","rated-label");const clear=action("clear","clear","解除",a.id);clear.setAttribute("aria-label","この作品の評価を解除");rating.append(rated,clear);info.append(rating);
 card.append(cover,info);updateCard(card,a);return card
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
function updateScrollGuide(){
 if(!guideEnabled)return;
 const guide=$("scrollGuide"),first=$("albums").firstElementChild;
 const viewport=window.visualViewport?.height||window.innerHeight;
 const canGuide=current.kind!=="home"&&first&&$("mobileNav").hidden&&!$("mobileMenu").open&&
  first.getBoundingClientRect().top>viewport-70;
 guide.hidden=!canGuide;
}
function render(){
 if(current.kind==="home")return;
 const visible=visibleAlbums(),artworks=artworkIndex();$("albums").replaceChildren(...visible.map((a,i)=>makeCard(a,i,artworks)));$("resultCount").textContent=visible.length+"作品";$("empty").hidden=visible.length!==0;updateSummary();observeMotionCards();queueMobileNav();
}
function setFilter(v){filter=v;document.querySelectorAll("[data-filter]").forEach(btn=>{btn.classList.toggle("active",btn.dataset.filter===filter);btn.setAttribute("aria-pressed",String(btn.dataset.filter===filter))});render();}
document.querySelectorAll("[data-filter]").forEach(btn=>btn.addEventListener("click",()=>setFilter(btn.dataset.filter)));
$("search").addEventListener("input",ev=>{query=ev.currentTarget.value;render()});
$("sort").addEventListener("change",ev=>{sort=ev.currentTarget.value;render()});
$("resetFilter").addEventListener("click",()=>{query="";$("search").value="";setFilter("all")});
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
 const link=location.origin+location.pathname+(current.kind==="home"?"":"?list="+encodeURIComponent(current.id));try{
  if(navigator.share){await navigator.share({title:"MUSIC RADAR",text:"音楽メディアの年間ベストと新譜を聴く",url:link});return}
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
     !["rank","countdown","rating","artist"].includes(saved.sort)||typeof saved.query!=="string")return null;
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
 const link=ev.target.closest(".cover, .album-title a, .listen, .secondary-links a");
 if(!link||!link.closest(".album")||current.kind==="home")return;
 const card=link.closest(".album");
 listeningReturn={list:current.id,id:card.dataset.id,y:window.scrollY,offset:card.getBoundingClientRect().top,
  filter,sort,query,savedAt:Date.now()};
 writeReturn(listeningReturn);
}
function restoreListeningPosition(){
 const state=listeningReturn;
 if(!state||state.list!==current.id||state.filter!==filter||state.sort!==sort||state.query!==query)return;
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
function restoreListeningControls(requested){
 if(!listeningReturn||listeningReturn.list!==requested){clearReturn();return false}
 const state=listeningReturn;filter=state.filter;sort=state.sort;query=state.query;
 $("search").value=query;
 document.querySelectorAll("[data-filter]").forEach(btn=>{
  btn.classList.toggle("active",btn.dataset.filter===filter);
  btn.setAttribute("aria-pressed",String(btn.dataset.filter===filter));
 });
 if("scrollRestoration" in history)history.scrollRestoration="manual";
 return true;
}
function setPressed(id,pressed){$(id).setAttribute("aria-pressed",String(pressed))}
function renderNav(){
 const isHome=current.kind==="home",isWeekly=current.kind==="weekly",isGenre=current.kind==="genre",isLibrary=["library","consensus"].includes(current.kind),isMedia=current.kind==="annual";
 $("annualPanel").hidden=isWeekly;$("annualAxis").hidden=false;$("weeklyPanel").hidden=!isWeekly;
 const showMedia=isMedia||isHome&&homeAxis==="media",showGenre=isGenre||isHome&&homeAxis==="genre";
 setPressed("mediaMode",showMedia);setPressed("genreMode",showGenre);setPressed("libraryMode",isLibrary);
 $("mediaPanel").hidden=!showMedia;$("genrePanel").hidden=!showGenre;$("libraryPanel").hidden=!isLibrary;
 const groups=genreGroups();
 $("genreTotal").textContent=groups.reduce((n,[,a])=>n+a.length,0)+"作品";
 $("genreLists").replaceChildren(...groups.map(([genre,rows])=>{const id="genre:"+genre,b=e("button","genre-button"+(current.id===id?" selected":""));b.type="button";b.append(e("span","",genreLabel(genre)),e("strong","",String(rows.length)));b.setAttribute("aria-pressed",String(current.id===id));b.onclick=()=>selectList(id);return b}));
 const publishers=[...new Set(annualLists().map(publisherOf))];
 $("mediaTotal").textContent=publishers.length+"媒体";
 $("mediaGuide").replaceChildren(...publishers.map(p=>{const item=e("div","media-entry");item.append(e("strong","",p),e("p","",media[p]||""));return item}));
 const activePublisher=isMedia?publisherOf(current):null;
 function navButton(label,selected,handler,count){
  const b=e("button",selected?"selected":"");b.type="button";b.append(e("span","",label));if(count!==undefined)b.append(e("span","nav-count",String(count)));
  b.setAttribute("aria-pressed",String(selected));b.onclick=handler;return b;
 }
 $("publishers").replaceChildren(...mediaGroups.flatMap(group=>{
  const members=group.id==="other"?publishers.filter(p=>mediaGroupOf(p).id==="other"):group.members.filter(p=>publishers.includes(p));
  if(!members.length)return [];
  const section=e("section","publisher-group");section.dataset.mediaTheme=group.id;section.setAttribute("aria-label",group.label);
  const head=e("div","publisher-group-heading");head.append(e("h3","",group.label));section.append(head);
  const buttons=e("div","collection-buttons publisher-buttons");
  buttons.append(...members.map(p=>{
   const items=forPublisher(p),selected=p===activePublisher;
   return navButton(p,selected,()=>{if(!selected)selectList(items.some(l=>l.id===lastMedia)?lastMedia:items[0].id)},items.length>1?items.length+"企画":undefined);
  }));
  section.append(buttons);
  if(members.includes(activePublisher)){
   section.dataset.selected="true";
   const details=e("div","selected-media");details.id="selectedMedia";details.setAttribute("aria-live","polite");
   details.setAttribute("aria-label",activePublisher+"の年間リスト");
   const items=forPublisher(activePublisher);
   if(items.length>1){
    const panel=e("div","selected-publications");panel.id="publicationListsPanel";
    const h=e("div","collection-label","年間リスト");h.id="publicationHeading";
    const sub=e("div","collection-buttons");sub.id="publicationLists";
    sub.append(...items.map(l=>navButton(publicationLabel(l),l.id===current.id,()=>selectList(l.id),l.rows.length)));
    panel.append(h,sub);details.append(panel);
   }
   if(items.length>1)section.append(details);
  }
  return [section];
 }));
 const related=isGenre?(genreSourceIds[current.label]||[]).map(id=>annualLists().find(l=>baseId(l)===id)).filter(Boolean):[];
 $("genreSourcePanel").hidden=!related.length;
 $("genreSourceLists").replaceChildren(...related.map(l=>navButton(publisherOf(l)+" · "+(l.publisher&&l.label===l.publisher?"年間ベスト":publicationLabel(l)),false,()=>selectList(l.id),l.rows.length)));
 const weeks=weeklyLists();
 const placeholder=e("option","","週別リストを選択");placeholder.value="";placeholder.disabled=true;
 $("weekList").replaceChildren(placeholder,...weeks.map(l=>{let o=e("option","",l.label+" · "+l.rows.length+"枚");o.value=l.id;return o}));
 $("weekList").value=isWeekly?current.id:"";
 setPressed("allLibrary",current.kind==="library");setPressed("consensus",current.kind==="consensus");
}
function setHomeVisibility(isHome){
 document.body.dataset.view=isHome?"home":"list";
 for(const id of ["listProgress","albumControls","albums"])$(id).hidden=isHome;
 if(isHome)$("empty").hidden=true;
}
function showHome(){
 current={id:"home",kind:"home",rows:[],sourceUrl:""};data=[];
 document.body.dataset.mediaTheme="neutral";$("hero").dataset.mediaTheme="neutral";
 $("heroContext").textContent="ANNUAL "+year;
 $("heroTitle").textContent="Best Albums of "+year;
 $("heroSubtitle").textContent="音楽メディアが選んだ年間ベストを、媒体・ジャンルから探す。";
 $("heroDescription").textContent=new Set(annualLists().map(publisherOf)).size+"媒体 · "+annualRows().length+"作品";
 for(const id of ["listSource","mediaDescription","listNote","footerSourceRow","footerListNote","sourceIndex"])$(id).hidden=true;
 setHomeVisibility(true);renderNav();queueMobileNav();
}
// Lists live on the year pages and /new/. Going there is a normal page visit, so Back works.
let leaving="",booting=true;
function leave(path,id,panel){
 const u=new URL(root+path,location.href);if(id)u.searchParams.set("list",id);
 leaving=u.href;if(panel)u.hash=panel;
 if(booting)location.replace(u);else location.href=u;
}
window.addEventListener("pageshow",ev=>{if(ev.persisted)leaving=""});
function selectList(id,updateURL=true,preserveSort=false){
 if((!id||id==="home")&&page!=="new"){showHome();return;}
 const weekly=page==="new"&&(!id||id==="home")||id.startsWith("weekly-");
 if(weekly!==(page==="new")||page==="top"){leave(weekly?"new/":year+"/",id);return;}
 setHomeVisibility(false);
 const genre=id.startsWith("genre:")?id.slice(6):null, group=genre&&genreGroups().find(([g])=>g===genre);
 current=group?{id,kind:"genre",label:genre,title:genre,sourceUrl:"",note:"同じ作品・同じ媒体は重複カウントせず、年間リストでの選出媒体数順。週次リストは集計対象外です。",rows:rankRows(group[1])}:id==="library"?{id:"library",kind:"library",label:"全作品一覧",title:"年間ベスト・毎週の新譜",sourceUrl:"",note:"年間ベストの選出媒体数が多い作品を先に表示します。週次のみの作品は選出数に含めません。",rows:libraryRows()}:id==="consensus"?{id:"consensus",kind:"consensus",label:"複数媒体選出ランキング",title:year+" Cross-media picks",sourceUrl:"",note:"年間ベストで2媒体以上に選ばれた作品を掲載媒体数順に表示。ジャンル別リストを含め、同一媒体は1回のみ集計します。週次の新譜リストは集計対象外です。",rows:consensusRows()}:lists.find(l=>l.id===id)||overall;
 const isWeekly=current.kind==="weekly",isGenre=current.kind==="genre",isLibrary=["library","consensus"].includes(current.kind),isMedia=current.kind==="annual";
 if(isMedia)lastMedia=current.id;else if(isGenre)lastGenre=current.id;else if(isLibrary)lastLibrary=current.id;
 data=(isWeekly||current.ranked===false?rankRows(current.rows):current.rows).map(metadata);
 const publisher=publisherOf(current);
 const mediaGroup=(isMedia||isWeekly)?mediaGroupOf(publisher):null;
 const theme=mediaGroup?.id||"neutral";
 document.body.dataset.mediaTheme=theme;
 $("hero").dataset.mediaTheme=theme;
 $("heroContext").textContent=isWeekly?"WEEKLY / NEW MUSIC FRIDAY":"ANNUAL "+year+" / "+(isGenre?"BY GENRE":isLibrary?"ALL ALBUMS":mediaGroup.label);
 $("heroTitle").textContent=isMedia||isWeekly?publisher:isGenre?genreLabel(current.label):current.kind==="consensus"?"MEDIA PICKS":"ALL ALBUMS";
 $("heroSubtitle").textContent=isGenre?year+" Best Albums · Across Publications":current.title;
 $("heroDescription").textContent=(isMedia&&forPublisher(publisher).length>1?publicationLabel(current)+" · ":"")+data.length+"作品";
 // Selected publication traits stay with the sticky hero, without duplication below buttons.
 $("mediaDescription").textContent=isMedia||isWeekly?media[publisher]||"":"";
 $("mediaDescription").hidden=!$("mediaDescription").textContent;
 $("listNote").textContent="";$("listNote").hidden=true;
 $("listSource").hidden=!current.sourceUrl;if(current.sourceUrl)$("listSource").href=current.sourceUrl;
 $("footerSourceRow").hidden=!current.sourceUrl;if(current.sourceUrl){$("footerSource").href=current.sourceUrl;$("footerSource").textContent=publisher+" – "+current.title;}
 $("sourceIndex").hidden=!current.verificationUrl;$("sourceIndexLink").href=current.verificationUrl||"./";
 const sourceNote=$("footerListNote");
 if(sourceNote){
  // Ordinary list-order information is apparent in the sort control or source link.
  sourceNote.textContent=current.showNote||!isMedia?current.note||"":"";
  sourceNote.hidden=!sourceNote.textContent;
 }
 $("activeList").textContent=isMedia?(publisher+(forPublisher(publisher).length>1?" · "+publicationLabel(current):"")):isWeekly?publisher+" · "+current.label:isGenre?genreLabel(current.label):current.label;
 const ranked=isMedia&&current.ranked!==false, crossMedia=isGenre||isLibrary,max=Math.max(...data.map(a=>a.rank),1),min=Math.min(...data.map(a=>a.rank),1);
 const firstRank=ranked?Math.min(...data.map(a=>a.rank))||1:min;
 $("sort").options[0].textContent=ranked?firstRank+"位 → "+max+"位":crossMedia?"選出媒体数が多い順":"掲載順";
 $("sort").options[1].textContent=ranked?max+"位 → "+firstRank+"位":crossMedia?"選出媒体数が少ない順":"逆順";
 if(!preserveSort)sort="rank";$("sort").value=sort;
 if(updateURL){clearReturn();const u=new URL(location.href);u.searchParams.set("list",current.id);history.replaceState(null,"",u)}
 renderNav();render();queueMobileNav();
}
// Mobile shortcuts navigate to the original controls; no duplicate lists or state.
const mobileViewport=matchMedia("(max-width: 760px)"),mobileMenu=$("mobileMenu"),mobileMenuButton=$("mobileMenuButton"),headerMenuButton=$("headerMenuButton");
const LIST_BAR_SPACE=44;
const scrollBehavior=()=>matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth";
function jumpToAlbums(){
 if(!leaving&&current.kind==="home")selectList(lastLibrary);
 if(leaving){location.href=leaving+"#albums";return;}
 const controls=$("albumControls"),albums=$("albums");
 // Desktop keeps its sticky filters; on mobile jump directly to the first artwork.
 (mobileViewport.matches?albums:controls).focus({preventScroll:true});
 const top=window.scrollY+albums.getBoundingClientRect().top-(mobileViewport.matches?LIST_BAR_SPACE:controls.offsetHeight)-8;
 window.scrollTo({top:Math.max(0,top),behavior:scrollBehavior()});
}
function jumpToPanel(id){
 if(leaving){location.href=leaving+"#"+id;return;}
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
 const narrowed=[BAR_FILTERS[filter],query.trim()&&"検索中"].filter(Boolean).join("・");
 $("barCount").textContent=(narrowed?narrowed+" ":"")+$("resultCount").textContent;
}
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
function openBrowseAxis(axis,fromDock=false){
 if(page==="new"){leave(year+"/",axis==="library"?"library":"",axis+"Panel");return;}
 // On the landing page, the tabs expose choices rather than guessing a list.
 if(current.kind==="home"&&(axis==="media"||axis==="genre")){
  homeAxis=axis;renderNav();queueMobileNav();
  if(fromDock)jumpToPanel(axis==="media"?"mediaPanel":"genrePanel");
  return;
 }
 const heading=$("browseHeading");
 const wasBrowsing=heading.getBoundingClientRect().top<=1&&current.kind!=="home";
 if(axis==="media"&&current.kind!=="annual")selectList(lastMedia);
 else if(axis==="genre"&&current.kind!=="genre"){const first=genreGroups()[0];if(first)selectList(lastGenre||"genre:"+first[0])}
 else if(axis==="library"&&!["library","consensus"].includes(current.kind))selectList(lastLibrary);
 if(fromDock||wasBrowsing)jumpToPanel(axis==="media"?"mediaPanel":axis==="genre"?"genrePanel":"libraryPanel");
}
function setMenuExpanded(expanded){for(const b of [mobileMenuButton,headerMenuButton])b.setAttribute("aria-expanded",String(expanded))}
function closeMobileMenu(){if(mobileMenu.open)mobileMenu.close();setMenuExpanded(false)}
function toggleMenu(){if(!mobileMenu.open){mobileMenu.showModal();setMenuExpanded(true)}else closeMobileMenu();queueMobileNav()}
$("mobileMedia").addEventListener("click",()=>{closeMobileMenu();openBrowseAxis("media",true)});
$("mobileGenre").addEventListener("click",()=>{closeMobileMenu();openBrowseAxis("genre",true)});
mobileMenuButton.addEventListener("click",toggleMenu);headerMenuButton.addEventListener("click",toggleMenu);
$("mobileMenuClose").addEventListener("click",closeMobileMenu);
mobileMenu.addEventListener("close",()=>{setMenuExpanded(false);queueMobileNav()});
mobileMenu.addEventListener("click",ev=>{if(ev.target===mobileMenu){const r=mobileMenu.getBoundingClientRect();if(ev.clientX<r.left||ev.clientX>r.right||ev.clientY<r.top||ev.clientY>r.bottom)closeMobileMenu()}});
mobileMenu.addEventListener("click",ev=>{const b=ev.target.closest("[data-mobile-action]");if(!b)return;const action=b.dataset.mobileAction;closeMobileMenu();
 if(action==="filters"){if(current.kind==="home")selectList(lastLibrary);jumpToPanel("albumControls")}
 else if(action==="weekly"){if(page==="new")jumpToPanel("weeklyPanel");else leave("new/")}
 else if(action==="genre")openBrowseAxis("genre",true);
 else if(action==="library"){selectList("library");jumpToPanel("libraryPanel")}
 else if(action==="consensus"){selectList("consensus");jumpToAlbums()}
 else if(action==="top")window.scrollTo({top:0,behavior:scrollBehavior()});
 else if(action==="backup"){$("recordHelp").open=true;jumpToPanel("recordHelp")}
});
window.addEventListener("scroll",queueMobileNav,{passive:true});
window.addEventListener("resize",queueMobileNav,{passive:true});
if(typeof ResizeObserver==="function"){
 new ResizeObserver(()=>{
  document.documentElement.style.setProperty("--browse-heading-height",$("browseHeading").getBoundingClientRect().height+"px");
  queueMobileNav();
 }).observe($("browseHeading"));
 new ResizeObserver(queueMobileNav).observe($("browseRegion"));
}
$("weekList").addEventListener("change",ev=>selectList(ev.target.value));
$("mediaMode").addEventListener("click",()=>openBrowseAxis("media"));
$("genreMode").addEventListener("click",()=>openBrowseAxis("genre"));
$("libraryMode").addEventListener("click",()=>openBrowseAxis("library"));
$("allLibrary").addEventListener("click",()=>selectList("library"));
$("consensus").addEventListener("click",()=>selectList("consensus"));
// Font comparison is opt-in, and never changes the normal site's typography.
const initialParams=new URLSearchParams(location.search);
if(initialParams.get("font-test")==="1"){
 const choice=$("fontChoice"), allowed=new Set([...choice.options].map(o=>o.value));
 const apply=variant=>{if(!allowed.has(variant))variant="current";choice.value=variant;if(variant==="current")delete document.body.dataset.fontVariant;else document.body.dataset.fontVariant=variant};
 apply(initialParams.get("font")||"current");$("fontTest").hidden=false;
 choice.addEventListener("change",()=>{apply(choice.value);const url=new URL(location.href);if(choice.value==="current")url.searchParams.delete("font");else url.searchParams.set("font",choice.value);history.replaceState(null,"",url)});
 $("fontTestExit").addEventListener("click",ev=>{ev.preventDefault();const url=new URL(location.href);url.searchParams.delete("font-test");url.searchParams.delete("font");location.href=url.href});
}
const requested=initialParams.get("list")||(initialParams.get("font-test")==="1"?overall.id:"home");
const returning=restoreListeningControls(requested);
const panel=location.hash.slice(1);
if(requested==="home"&&panel==="genrePanel")homeAxis="genre";
selectList(requested,false,returning);
booting=false;
if(leaving)return;
if(returning)queueListeningRestore();
else if(["albums","albumControls","mediaPanel","genrePanel","libraryPanel","recordHelp"].includes(panel)){
 // Arriving from a menu on another page: go straight to the part that was chosen.
 history.replaceState(history.state,"",location.pathname+location.search);
 requestAnimationFrame(()=>panel==="albums"?jumpToAlbums():jumpToPanel(panel));
}
})().catch(err=>{
 console.error(err);
 const notice=document.createElement("p");
 notice.setAttribute("role","alert");
 notice.textContent="作品データを読み込めませんでした。再読み込みしてください（ローカルではHTTPサーバーで開いてください）。";
 document.querySelector("main").prepend(notice);
});
