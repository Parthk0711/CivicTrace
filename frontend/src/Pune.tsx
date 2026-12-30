// Original vector streetscape inspired by Pune's fort walls, hills and elevated metro.
export function Pune() {
  return <svg className="pune" aria-hidden="true" viewBox="0 0 850 500" xmlns="http://www.w3.org/2000/svg">
    <defs>
      <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop stopColor="#d9f0f4"/><stop offset="1" stopColor="#fff6da"/></linearGradient>
      <linearGradient id="mist"><stop stopColor="#f2f9fa"/><stop offset=".32" stopColor="#f2f9fa" stopOpacity="0"/></linearGradient>
      <linearGradient id="stone"><stop stopColor="#f6be82"/><stop offset=".55" stopColor="#de8851"/><stop offset="1" stopColor="#a85131"/></linearGradient>
      <pattern id="windows" width="9" height="13" patternUnits="userSpaceOnUse"><path fill="#ecfaf7" opacity=".58" d="M0 1h6v8H0z"/></pattern>
      <pattern id="brick" width="31" height="16" patternUnits="userSpaceOnUse"><path stroke="#713721" opacity=".3" fill="none" d="M0 0H31V8H0M16 8v8"/></pattern>
      <pattern id="rail" width="19" height="8" patternUnits="userSpaceOnUse"><path d="M1 0v8" stroke="#36586a" strokeWidth="2"/></pattern>
      <g id="tree">
        <path fill="#277b72" d="M-34 2Q-55-15-32-28Q-34-53-10-50Q5-70 20-47Q44-47 34-25Q59-10 36 3Z"/>
        <path fill="#62a37b" d="M-43-9Q-49-20-33-29Q-34-53-10-50Q5-70 20-47Q-5-47-3-26Q-29-30-29-11Z"/>
        <path d="M0 21L2-34M1-5L-20-30M1-10L22-29" stroke="#194d50" fill="none" strokeWidth="3"/>
      </g>
      <g id="tower">
        <path fill="url(#stone)" d="M-46 0h92l8 119q-54 14-108 0z"/>
        <path fill="url(#brick)" d="M-46 0h92l8 119q-54 14-108 0z"/>
        <path fill="#8b482e" d="M-50 1q50 9 100 0v11q-50 12-100 0zM-52 89q51 11 104 0v6q-52 11-104 0z"/>
        <path fill="#fec991" d="M-49-5q49 10 98 0v7q-49 12-98 0z"/>
        {Array.from({length:8},(_,i)=><path key={i} d="M0 0v-12q5-10 10 0V1z" transform={'translate('+(-47+i*12)+' '+(1-Math.abs(i-3.5)*1.5)+')'} fill={i>5?'#bd683e':'#efac72'}/>)}
        {[-32,-12,10,31].map(x=><path key={x} d="M0 0v-13q3-6 6 0V0z" fill="#66392e" transform={'translate('+x+' '+(49-Math.abs(x)*.15)+')'}/>)}
      </g>
      <g id="gateWindow">
        <path fill="#532f28" d="M0 0v-19q9-17 18 0V0z"/>
        <path d="M-1-1v-19q9-18 20 0V0M9 0v-24" stroke="#ffc590" strokeWidth="2" fill="none"/>
      </g>
      <g id="bird"><path stroke="#345d6c" strokeWidth="2.5" strokeLinecap="round" fill="none" d="M0 0q8-3 12 4Q15-3 24-4"/></g>
    </defs>
    <path fill="url(#sky)" d="M0 0h850v500H0z"/>
    <circle cx="532" cy="187" r="110" fill="#fff1c7"/><circle cx="532" cy="187" r="88" fill="#ffcf82"/>
    <g fill="#fff" opacity=".78">
      <path d="M72 190q11-14 34-12q13-31 47-12q17-5 29 10l68 14zM441 142l80-12q21-25 47-10q23-44 68-4q38-6 44 15l72 11zM217 102l45-10q20-22 45-10q39-30 72 9l36 11z"/>
    </g>
    <use href="#bird" x="405" y="115"/><use href="#bird" transform="translate(449 85) scale(.8)"/><use href="#bird" transform="translate(438 131) scale(.55)"/>
    <path fill="#afd7d1" d="M0 338l100-73 71 3 81-46 94 22 68-32 75 16 51-24 67 15 54-43 54 6 57-42 78 26v270H0z"/>
    <path fill="#82bcb7" d="M0 389l161-96 104-4 66-30 78 13 49-25 65-8 34-24 48 1 59 21 116-40 70-4v259H0z"/>
    {Array.from({length:25},(_,i)=>{
      const h=40+((i*71)%91), x=46+i*34
      return <g key={i} transform={'translate('+x+' '+(359-h)+')'}>
        <rect width="32" height={h} fill={i%2?'#739fac':'#8ebec3'}/><rect x="4" y="-6" width="21" height="7" fill="#779da7"/>
        <rect width="30" height={h} fill="url(#windows)"/><rect x="26" width="7" height={h} fill="#5f8c9a"/>
      </g>
    })}
    <g transform="translate(660 131)"><path fill="#658797" d="M0 206V54h5V32h7V13h15v19h7v22h6v152z"/>
      <path d="M19-14v32M10 47v151m10-169v169m10-151v151" stroke="#d6edec" strokeWidth="3"/></g>
    <g transform="translate(196 168)">
      <path d="M-24 190V74l10-8v-9h28v9l10 8v116z" fill="#cd8054"/>
      <path d="M-19 59q0-12 9-16V27Q0 22 0 0q0 21 10 27v16q9 4 9 16z" fill="#a0543a"/>
      <path d="M-17 56h34m-28-15h22M0 0v-23l22 6-22 6" stroke="#f59b39" strokeWidth="3"/>
      <use href="#gateWindow" x="-9" y="100"/>
    </g>
    <g transform="translate(0 300) rotate(-3)">
      {[101,268,495,684,841].map(x=><path key={x} transform={'translate('+x+' 0)'} fill="#537987" d="M-33 0h66L10 34v129H-9V34z"/>)}
      <path d="M75 0h816v16H75z" fill="#355b6b"/><path d="M75-5h816v11H75z" fill="#8bacb5"/>
      <path d="M75-14h816v9H75z" fill="url(#rail)" stroke="#456b76" strokeWidth="2"/>
      <g transform="translate(472 -52)"><path d="M0 34Q18 1 42 0H440V41H0Z" fill="#f7f8ec"/>
        <path d="M1 33L13 19H430v15z" fill="#028e95"/><path fill="#18394e" d="M7 26Q23 5 38 5l-7 22z"/>
        <path fill="#f08e49" d="M0 34h440v4H0z"/>
        {[36,151,266].map(x=><g key={x} transform={'translate('+x+' 0)'}><rect x="3" y="8" width="106" height="18" rx="3" fill="#204359"/>
          <path stroke="#7599a7" strokeWidth="3" d="M113 2v37M53 8v19M18 8v19M89 8v19"/><path d="M30 2v31m46-31v31" stroke="#fff" strokeWidth="6"/></g>)}
      </g>
    </g>
    <path fill="#598d78" d="M0 382L850 306V500H0z"/>
    {Array.from({length:14},(_,i)=><use key={i} href="#tree" transform={'translate('+i*68+' '+(382-i*2)+') scale('+(1+i%4*.16)+')'}/>)}
    <path fill="#d9935f" d="M100 434V349l550-28v115z"/><path fill="url(#brick)" d="M100 434V349l550-28v115z"/>
    <path stroke="#773c30" strokeWidth="7" d="M100 355l550-28M100 412l550-21"/>
    <g transform="translate(389 430)">
      <path d="M-134 2v-136h268V2" fill="#c87548"/><path d="M-134 2v-136h268V2" fill="url(#brick)"/>
      <use href="#tower" transform="translate(-130 -126)"/><use href="#tower" transform="translate(133 -126)"/>
      <path fill="#995235" d="M-88 2v-141h176V2z"/>
      <path fill="#e8a96e" d="M-78 2v-137h156V2z"/><path fill="url(#brick)" d="M-78 2v-137h156V2z"/>
      <path fill="#b26239" d="M-53 2v-72Q-49-99 0-119Q49-99 53-70V2Z"/>
      <path fill="#492f2a" d="M-44 2v-69Q-43-92 0-108Q43-92 44-67V2Z"/>
      <path stroke="#885137" strokeWidth="3" d="M0 2v-106M-43-56h86M-43-19h86"/>
      {[-32,-19,-7,7,19,32].map(x=><path key={x} stroke="#dfa769" strokeDasharray="2 9" strokeWidth="3" d={'M'+x+' -74v74'}/>)}
      <path d="M-92-138h184v17H-92z" fill="#733928"/>
      <path d="M-83-139v-55H83v55z" fill="#c8723b"/>
      <path d="M-88-143H88M-88-186H88" stroke="#f6c083" strokeWidth="5"/>
      {[-75,-48,-21,4,30,57].map(x=><use href="#gateWindow" key={x} x={x} y="-148"/>)}
      <path fill="#873f28" d="M-106-188L-73-212H74L106-188z"/><path fill="#da7441" d="M-103-193l30-22H72l30 22z"/>
      <path d="M-43-212v-34h86v34z" fill="#edac6d"/>
      {[-34,-9,16].map(x=><use href="#gateWindow" key={x} x={x} y="-215"/>)}
      <path d="M-59-244l33-21h53l32 21z" fill="#9e4629"/><path d="M-60-244H60M-91-191H91" stroke="#633428" strokeWidth="5"/>
      <path stroke="#5d4038" strokeWidth="3" d="M0-263v-70"/>
      <path fill="#f47827" d="M1-332q28-4 37 3t27 4l-22 7 17 9q-29 4-39-4t-20-4z"/>
    </g>
    <path fill="#88a864" d="M0 442Q377 422 850 433V500H0Z"/>
    <path fill="#f9dbac" d="M343 430h91l243 70H126z"/>
    <path fill="#e6b886" d="M345 430h18L249 500H110zM420 430h12l265 70h-54z"/>
    <path fill="#347964" d="M10 452h293l-95 30H0M486 449h364v38H625z"/>
    <use href="#tree" transform="translate(146 413) scale(1.45)"/><use href="#tree" transform="translate(614 410) scale(1.32)"/>
    <use href="#tree" transform="translate(780 397) scale(2.7)"/>
    <path d="M850 80Q771 102 791 153Q702 123 699 202Q664 230 740 238Q785 243 828 200L850 222" fill="#277769"/>
    <path d="M850 65Q766 67 751 141Q692 128 676 182Q742 176 748 157Q824 172 850 98" fill="#529c78"/>
    <path d="M828 464L818 134M821 283Q812 222 748 192M820 244L842 190" stroke="#194d50" strokeWidth="11" fill="none"/>
    {[218,565,707].map((x,i)=><g key={x} transform={'translate('+x+' 459) scale('+(i===2?1.4:1)+')'}>
      <path stroke="#1c414d" strokeWidth="4" d="M0 0v-111m-7 111H7M-11-111h22"/>
      <path d="M-9-132L0-144L9-132V-110H-9Z" fill="#1c414d"/><path d="M-6-130H6V-115H-6Z" fill="#ffe9ab"/></g>)}
    <path d="M0 0h850v500H0z" fill="url(#mist)"/>
    <path fill="#1c5956" d="M572 500Q581 473 601 476Q629 436 667 467Q698 438 730 465Q741 423 778 444Q817 401 850 423V500Z"/>
    <path fill="#133e43" d="M688 500Q700 476 732 488Q783 438 806 467Q831 434 850 444V500Z"/>
  </svg>
}
