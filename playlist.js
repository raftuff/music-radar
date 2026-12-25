"use strict";
// The cover shrinks with the scroll until it rests in a slim bar at the top.
// Without this script the page simply scrolls as usual.
(()=>{
const slot=document.querySelector(".playlist-cover-slot"),cover=slot?.querySelector("img"),bar=document.querySelector(".playlist-mini");
if(!cover||!bar)return;
const TOP=8,SMALL=56,RADIUS=6;
const reduced=matchMedia("(prefers-reduced-motion: reduce)");
let frame=0;
function update(){
 frame=0;
 const {left,top,bottom,width}=slot.getBoundingClientRect();
 // Keep the lower edge where it would naturally be, so the cover never overlaps the songs.
 const size=Math.max(SMALL,Math.min(width,bottom-TOP)),small=size===SMALL;
 const pinned=reduced.matches?small:top<TOP;
 cover.classList.toggle("pinned",pinned);
 bar.classList.toggle("visible",small);
 const scale=size/width;
 cover.style.cssText=pinned?`left:${left}px;width:${width}px;transform:scale(${scale});border-radius:${RADIUS/scale}px`:"";
}
const queue=()=>{if(!frame)frame=requestAnimationFrame(update)};
addEventListener("scroll",queue,{passive:true});
addEventListener("resize",queue,{passive:true});
addEventListener("pageshow",queue);
update();
})();
