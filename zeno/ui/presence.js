(() => {
  const canvas = document.getElementById('presence-core');
  const ctx = canvas.getContext('2d');
  if (!ctx) return;
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const tau = Math.PI * 2;
  const pointCount = 1680;
  const dots = Array.from({length:pointCount}, (_,id)=>{
    const y=1-2*(id+.5)/pointCount;
    return {y,rim:Math.sqrt(1-y*y),azimuth:id*2.39996323,seed:(id*37%113)/113};
  });
  const atmosphere=Array.from({length:154},(_,id)=>({
    azimuth:id*2.39996323, radius:1.04+(id*71%101)/120,
    height:-1+(id*83%109)/54, light:(id*29%97)/97
  }));
  const colors={online:'88,220,255',listening:'109,255,199',thinking:'180,147,255',speaking:'146,193,255',offline:'152,164,188'};
  const samples=Array.from({length:87},(_,i)=>[Math.cos(tau*i/86),Math.sin(tau*i/86)]);
  let previous=-Infinity, rotation=0, energy=0, previousState='', lastWidth=0, lastHeight=0;
  let radiated=0;

  function draw(now){
    requestAnimationFrame(draw);
    if(document.hidden||activeView!=='home'||now-previous<29)return;
    const width=canvas.clientWidth,height=canvas.clientHeight;
    if(!width||!height)return;
    const state=document.body.dataset.state||'offline';
    const reduced=motion.matches;
    if(reduced&&state===previousState&&width===lastWidth&&height===lastHeight)return;
    const delta=Math.min(70,now-previous);
    previous=now;previousState=state;lastWidth=width;lastHeight=height;
    const ratio=Math.min(1.5,devicePixelRatio||1);
    if(canvas.width!==Math.round(width*ratio)||canvas.height!==Math.round(height*ratio)){
      canvas.width=Math.round(width*ratio);canvas.height=Math.round(height*ratio);
    }
    ctx.setTransform(ratio,0,0,ratio,0,0);
    ctx.clearRect(0,0,width,height);
    const t=reduced?0:now/1000;
    const input=state==='listening'?Math.min(1,Number(presenceStream.level||0)*8):0;
    const speech=state==='speaking'?Math.min(1,Number(presenceStream.speech_level||0)*5):0;
    const target=reduced?0:Math.max(input,speech);
    energy+=(target-energy)*(target>energy?.57:.135);
    radiated+=(energy-radiated)*.066;
    const base=Math.min(width*.272,height*.357,223);
    const radius=base*(1+energy*.078);
    rotation+=reduced?0:delta/1000*(state==='thinking'?.37:.16)+energy*.009;
    const cx=width/2,cy=height*.515;
    const tint=(alpha)=>`rgba(${colors[state]||colors.online},${alpha})`;
    const halo=(width,stops)=>{
      const fill=ctx.createRadialGradient(0,0,0,0,0,width);
      for(const [position,opacity] of stops)fill.addColorStop(position,tint(opacity));
      ctx.fillStyle=fill;ctx.fillRect(-width,-width,width*2,width*2);
    };
    function circle(r,opacity,from=0,to=tau,line=1){
      ctx.beginPath();ctx.arc(0,0,r,from,to);ctx.strokeStyle=tint(opacity);ctx.lineWidth=line;ctx.stroke();
    }
    ctx.save();ctx.translate(cx,cy);
    halo(base*2.22,[[0,.08],[.35,.11+energy*.14],[.58,.081],[1,0]]);

    // Calibration rings stay still while the light inside them flows.
    circle(base*1.23,.18);circle(base*1.36,.16);circle(base*1.61,.08);
    for(let i=0;i<80;i++){
      const a=i*tau/80, x=Math.cos(a),y=Math.sin(a);
      const inner=base*(i%10===0?1.29:1.335),outer=base*1.36;
      ctx.strokeStyle=tint(i%10===0?.49:.2);
      ctx.beginPath();ctx.moveTo(x*inner,y*inner);ctx.lineTo(x*outer,y*outer);ctx.stroke();
    }
    if(state!=='offline'){
      const arc=.47+radiated*.7;
      circle(base*(1.42+radiated*.13),.28+radiated*.37,t*.26-1.05,t*.26-1.05+arc,1.6);
      circle(base*1.42,.28,-t*.23+1.7,-t*.23+2.52,1.6);
    }
    for(const mote of atmosphere){
      const angle=mote.azimuth+t*(.08+mote.light*.06);
      const orbit=base*(mote.radius+radiated*mote.light*.13);
      const x=Math.cos(angle)*orbit,y=Math.sin(angle)*orbit*.65+mote.height*base*.44;
      ctx.fillStyle=tint(.12+mote.light*.31+radiated*.15);
      const grain=.65+mote.light*1.14;
      ctx.fillRect(x,y,grain,grain);
    }

    ctx.globalCompositeOperation='lighter';
    const core=ctx.createRadialGradient(-radius*.14,-radius*.18,0,0,0,radius*1.12);
    core.addColorStop(0,tint(.19+energy*.14));
    core.addColorStop(.64,tint(.045));core.addColorStop(.93,tint(.15));core.addColorStop(1,tint(0));
    ctx.fillStyle=core;ctx.fillRect(-radius*1.15,-radius*1.15,radius*2.3,radius*2.3);
    const pitch=.28+Math.sin(t*.48)*.085;
    const cp=Math.cos(pitch),sp=Math.sin(pitch);
    // Light filaments follow latitude bands deformed by a travelling pressure wave.
    for(let band=1;band<=29;band++){
      const y=(band-15)/15;
      const rim=Math.sqrt(1-y*y);
      ctx.beginPath();
      let first=true;
      for(const [ca,sa] of samples){
        const depth=sa*rim;
        const fold=Math.sin(ca*6+sa*2-y*8+t*1.34)*(.05+energy*.094)
                    + Math.sin(y*13-depth*7-t*1.12)*(.02+radiated*.071);
        const gy=(y+fold*rim)*radius;
        const x=ca*rim*radius*(1+fold),py=gy*cp-depth*radius*sp;
        if(first){ctx.moveTo(x,py);first=false;}else ctx.lineTo(x,py);
      }
      ctx.strokeStyle=tint((state==='offline'?.035:.13)+energy*.08+(band%6===0?.13:0));
      ctx.lineWidth=band%6===0?1.05:.52;ctx.stroke();
    }
    for(const {y,rim,azimuth,seed} of dots){
      const angle=azimuth+rotation;
      const ca=Math.cos(angle),sa=Math.sin(angle);
      const depth=sa*rim;
      const turbulence=Math.sin(y*9.5+ca*5+t*1.52)*(.059+energy*.067)
                       + Math.sin(t*2.42-depth*7+y*9)*(.028+radiated*.075);
      const x=ca*rim*(1+turbulence)*radius;
      const h=y+turbulence*rim;
      const py=(h*cp-depth*sp)*radius;
      const facing=(depth*cp+h*sp+1)*.5;
      const alpha=.12+Math.pow(facing,1.6)*.45+seed*.22;
      const grain=.58+seed*.8+facing*.65;
      ctx.fillStyle=seed>.92?`rgba(228,250,255,${alpha})`:tint(alpha);
      ctx.fillRect(x,py,grain,grain);
      if(seed>.96){
        ctx.fillStyle=tint(.043+energy*.052);
        ctx.fillRect(x-2,py-2,grain+4,grain+4);
      }
    }
    circle(base*1.02,.1+energy*.22);
    ctx.restore();
  }
  requestAnimationFrame(draw);
})();
