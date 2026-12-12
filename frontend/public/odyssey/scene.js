/* Offline Cesium scene. The timeline is in cinematic seconds, all local dimensions in metres. */
const C = Cesium;
const vec = (x,y,z) => new C.Cartesian3(x,y,z);
const add = (a,b) => C.Cartesian3.add(a,b,new C.Cartesian3());
const sub = (a,b) => C.Cartesian3.subtract(a,b,new C.Cartesian3());
const mul = (a,k) => C.Cartesian3.multiplyByScalar(a,k,new C.Cartesian3());
const unit = a => C.Cartesian3.normalize(a,new C.Cartesian3());
const mix = (a,b,t) => C.Cartesian3.lerp(a,b,t,new C.Cartesian3());
const clamp = x => Math.min(1,Math.max(0,x));
const smooth = x => { x=clamp(x); return x*x*(3-2*x); };
const emit = (type,data={}) => parent.postMessage({odyssey:true,type,...data},location.origin);
let viewer, controls={camera:'Cinematic',quality:'Balanced',speed:1,playing:false,time:0};
let started=false;
let missionAudio;
let touchdown;
async function start(site) {
  const earthRadius=6378137, moonRadius=1737400;
  const moonCenter=mul(unit(vec(-.84,-.54,.07)),384400000);
  const widget=new C.CesiumWidget('scene',{globe:false,baseLayer:false,skyAtmosphere:new C.SkyAtmosphere(),useDefaultRenderLoop:false,msaaSamples:1});
  viewer=widget;
  const scene=widget.scene;
  scene.screenSpaceCameraController.enableInputs=false;
  scene.fog.enabled=false;
  scene.sun.show=false; scene.moon.show=false;
  scene.light=new C.DirectionalLight({direction:unit(vec(-0.9,-0.55,-0.7)),intensity:1.62});
  scene.skyAtmosphere.perFragmentAtmosphere=true;
  scene.shadowMap.enabled=true;scene.shadowMap.softShadows=true;scene.shadowMap.maximumDistance=1100;
  const models=await Promise.all(['saturn-v','apollo-module'].map(name=>C.Model.fromGltfAsync({url:'./'+name+'.glb',shadows:C.ShadowMode.ENABLED,incrementallyLoadTextures:false})));
  const [rocket,lander]=models.map(m=>scene.primitives.add(m));
  function body(center,r,texture) {
    const geometry=new C.EllipsoidGeometry({radii:vec(r,r,r),slicePartitions:256,stackPartitions:128,vertexFormat:C.MaterialAppearance.MaterialSupport.TEXTURED.vertexFormat});
    return scene.primitives.add(new C.Primitive({geometryInstances:new C.GeometryInstance({geometry,modelMatrix:C.Matrix4.fromTranslation(center)}),
      appearance:new C.MaterialAppearance({material:C.Material.fromType('Image',{image:texture}),translucent:false,closed:true}),asynchronous:false}));
  }
  const earth=body(vec(0,0,0),earthRadius,'./earth.jpg');
  const moon=body(moonCenter,moonRadius,'./moon.jpg');
  moon.appearance.material.uniforms.color=new C.Color(.48,.48,.48,1);
  // The local sequence is intentionally detached from the globe for an unregistered upload.
  const geo=site.lonLat;
  const sphere=new C.Ellipsoid(moonRadius,moonRadius,moonRadius);
  const surface=geo ? C.Cartesian3.fromDegrees(geo[0],geo[1],0,sphere) : vec(-moonRadius,0,0);
  const lunarFrame=C.Transforms.eastNorthUpToFixedFrame(surface,sphere);
  C.Matrix4.setTranslation(lunarFrame,add(moonCenter,surface),lunarFrame);
  const earthSite=C.Cartesian3.fromDegrees(-80.604,28.608,0,new C.Ellipsoid(earthRadius,earthRadius,earthRadius));
  const earthFrame=C.Transforms.eastNorthUpToFixedFrame(earthSite);
  const point=(f,p)=>C.Matrix4.multiplyByPoint(f,p,new C.Cartesian3());
  const direction=(f,p)=>C.Matrix4.multiplyByPointAsVector(f,p,new C.Cartesian3());
  const {width,height,gsd,pixel,grid}=site;
  const dm=grid?.native_dem_dimensions_px, bounds=grid?.bounds_projected_m;
  function elevation(x,y) {
    if (!dm || !bounds || !grid.available) return null;
    const col=((site.projected[0]+x-bounds[0])*dm[0]/(bounds[2]-bounds[0])-0.5)/grid.stride;
    const row=((bounds[3]-site.projected[1]-y)*dm[1]/(bounds[3]-bounds[1])-0.5)/grid.stride;
    const ix=Math.floor(col),iy=Math.floor(row),a=grid.elevation_grid_m;
    const z=[a[iy]?.[ix],a[iy]?.[ix+1],a[iy+1]?.[ix],a[iy+1]?.[ix+1]];
    if(!z.every(Number.isFinite))return null;
    const u=col-ix,v=row-iy; return (1-v)*(z[0]*(1-u)+z[1]*u)+v*(z[2]*(1-u)+z[3]*u);
  }
  const base=elevation(0,0),positions=[],uv=[],indices=[],valid=[];
  const divisions=base===null?1:96;
  // Split both axes at the candidate so the exact contact vertex survives DEM decimation.
  function fraction(i,pivot){const t=i/divisions;return divisions===1?t:t<=.5?2*t*pivot:pivot+(2*t-1)*(1-pivot);}
  for(let r=0;r<=divisions;r++)for(let c=0;c<=divisions;c++){
    const u=fraction(c,pixel[0]/width),v=fraction(r,pixel[1]/height);
    const x=(u*width-pixel[0])*gsd,y=(pixel[1]-v*height)*gsd;
    const h=base===null?0:elevation(x,y); valid.push(h!==null);
    positions.push(x,y,h===null?0:h-(base??0)); uv.push(u,1-v);
    const a=r*(divisions+1)+c,b=a-divisions-1;
    if(r&&c&&[a,a-1,b,b-1].every(i=>valid[i]))indices.push(b-1,a-1,b,b,a-1,a);
  }
  const geom=new C.Geometry({attributes:{position:new C.GeometryAttribute({componentDatatype:C.ComponentDatatype.DOUBLE,componentsPerAttribute:3,values:new Float64Array(positions)}),st:new C.GeometryAttribute({componentDatatype:C.ComponentDatatype.FLOAT,componentsPerAttribute:2,values:new Float32Array(uv)})},indices:new Uint16Array(indices),primitiveType:C.PrimitiveType.TRIANGLES,boundingSphere:C.BoundingSphere.fromVertices(positions)});
  const image=new Image(); image.crossOrigin='anonymous'; image.src=site.image; await image.decode();
  // Sample only the shipped analysis texture. The small contrast adjustment
  // restores detail at grazing angles without adding synthetic relief.
  const reliefMaterial=new C.Material({fabric:{uniforms:{image,texel:new C.Cartesian2(1/image.width,1/image.height),contactPoint:new C.Cartesian2(),footprintUV:new C.Cartesian2(site.spanX/(width*gsd),site.spanY/(height*gsd)),contactStrength:0.0},source:`
    czm_material czm_getMaterial(czm_materialInput materialInput) {
      czm_material m=czm_getDefaultMaterial(materialInput);
      vec2 uv=materialInput.st;
      vec3 c=texture(image,uv).rgb;
      vec3 blur=(texture(image,uv+vec2(texel.x,0.)).rgb+texture(image,uv-vec2(texel.x,0.)).rgb
        +texture(image,uv+vec2(0.,texel.y)).rgb+texture(image,uv-vec2(0.,texel.y)).rgb)*.25;
      vec3 sharp=clamp(c+(c-blur)*.41,0.,1.);
      float sun=max(dot(materialInput.normalEC,czm_lightDirectionEC),0.);
      vec2 offset=(uv-contactPoint)/footprintUV;
      float occlusion=exp(-4.5*dot(offset,offset))*contactStrength;
      m.diffuse=sharp*mix(.73,1.12,sun)*(1.-occlusion);
      return m;
    }`},translucent:false});
  // Render regional coordinates in a separate local frame so a coarse global sphere cannot occlude relief.
  const patchFrame=C.Matrix4.clone(lunarFrame);
  const patch=scene.primitives.add(new C.Primitive({geometryInstances:new C.GeometryInstance({geometry:C.GeometryPipeline.computeNormal(geom),modelMatrix:patchFrame}),appearance:new C.MaterialAppearance({material:reliefMaterial,flat:true,faceForward:true,translucent:false}),asynchronous:false,shadows:C.ShadowMode.RECEIVE_ONLY}));

  const landScale=site.span/6.427;
  const descentHeight=Math.min(65*site.span, .33*gsd*Math.min(pixel[0],width-pixel[0],pixel[1],height-pixel[1]));
  function pose(model,frame,p,heading,scale) {
    const rot=C.Matrix3.fromRotationZ(heading);
    const local=C.Matrix4.fromRotationTranslation(rot,p);
    const matrix=C.Matrix4.multiply(frame,local,new C.Matrix4());
    model.modelMatrix=model===lander?C.Matrix4.multiplyByScale(matrix,vec(site.spanX/6.427,site.spanY/6.427,scale),new C.Matrix4()):C.Matrix4.multiplyByUniformScale(matrix,scale,new C.Matrix4());
  }
  const timelineEnd=100, contact=96;
  const dust=scene.primitives.add(new C.PointPrimitiveCollection({modelMatrix:patchFrame}));
  for(let i=0;i<240;i++)dust.add({position:vec(0,0,0),pixelSize:2,color:C.Color.GRAY,show:false});
  const flame=scene.primitives.add(new C.BillboardCollection());

  const smoke=scene.primitives.add(new C.BillboardCollection({modelMatrix:earthFrame}));
  const cloud=document.createElement('canvas'); cloud.width=cloud.height=128;
  const cg=cloud.getContext('2d');
  for(let i=0;i<42;i++){const a=i*2.39996,r=31*Math.sqrt(i/42),x=64+r*Math.cos(a),y=64+r*Math.sin(a),rad=18+9*Math.sin(i*1.3);
    const g=cg.createRadialGradient(x,y,0,x,y,rad);g.addColorStop(0,'rgba(205,201,192,.26)');g.addColorStop(1,'rgba(120,115,107,0)');cg.fillStyle=g;cg.fillRect(0,0,128,128);}
  for(let i=0;i<65;i++)smoke.add({image:cloud,position:vec(0,0,0),sizeInMeters:true});
  const streaks=scene.primitives.add(new C.BillboardCollection({modelMatrix:patchFrame}));
  for(let i=0;i<60;i++)streaks.add({position:vec(0,0,0),image:cloud,sizeInMeters:true});
  const jet=document.createElement('canvas');jet.width=128;jet.height=256;
  const jetCtx=jet.getContext('2d'),pixels=jetCtx.createImageData(128,256);
  for(let y=0;y<256;y++)for(let x=0;x<128;x++){
    const depth=y/255,r=Math.abs((x-63.5)/64),radius=.13+.75*depth;
    const core=Math.exp(-4*r*r/(radius*radius))*Math.pow(1-depth,.85);
    const bands=.89+.11*Math.cos(33*depth)*Math.exp(-3*depth),i=(y*128+x)*4;
    pixels.data[i]=255;pixels.data[i+1]=162+78*core;pixels.data[i+2]=92+144*core;pixels.data[i+3]=Math.round(235*core*bands);
  }
  jetCtx.putImageData(pixels,0,0);
  const plume=flame.add({position:earthSite,image:jet,sizeInMeters:true,verticalOrigin:C.VerticalOrigin.TOP});
  // The assembled GLB shares hull meshes across stages. Clip both instances in model
  // coordinates during separation to retain the source textures on each stage.
  const stageShader=(lower)=>new C.CustomShader({uniforms:{u_separate:{type:C.UniformType.FLOAT,value:0}},fragmentShaderText:
    'void fragmentMain(FragmentInput fsInput, inout czm_modelMaterial material) { if (u_separate > 0.5 && fsInput.attributes.positionMC.y '+(lower?'>':'<')+' 4.4) discard; }'});
  const upperShader=stageShader(false),lowerShader=stageShader(true);
  rocket.customShader=upperShader;
  // Preserve texture maps and add restrained, rough metallic response to the gold foil.
  lander.customShader=new C.CustomShader({fragmentShaderText:`void fragmentMain(FragmentInput fsInput, inout czm_modelMaterial material){
    float foil=smoothstep(0.08,0.26,material.diffuse.r-material.diffuse.b);
    vec3 p=fsInput.attributes.positionMC;
    float grain=.5+.5*sin(p.x*183.+sin(p.z*229.))*sin(p.y*131.);
    material.diffuse*=mix(1.,.82+.13*grain,foil);
    material.specular=mix(material.specular,vec3(.53,.32,.12),foil*.7);
    material.roughness=mix(material.roughness,.32+.22*grain,foil);
  }`});
  const booster=scene.primitives.add(await C.Model.fromGltfAsync({url:'./saturn-v.glb',customShader:lowerShader}));
  const beams=[];
  function beam(a,b,width,color){
    const center=mix(a,b,.5),delta=sub(b,a),axis=unit(delta);
    const x=unit(C.Cartesian3.cross(axis,Math.abs(axis.z)>.95?vec(1,0,0):vec(0,0,1),new C.Cartesian3()));
    const y=C.Cartesian3.cross(axis,x,new C.Cartesian3());
    const rot=new C.Matrix3(x.x,y.x,axis.x,x.y,y.y,axis.y,x.z,y.z,axis.z);
    const matrix=C.Matrix4.multiply(earthFrame,C.Matrix4.fromRotationTranslation(rot,center),new C.Matrix4());
    beams.push(new C.GeometryInstance({geometry:C.BoxGeometry.fromDimensions({dimensions:vec(width,width,C.Cartesian3.magnitude(delta)),vertexFormat:C.PerInstanceColorAppearance.VERTEX_FORMAT}),modelMatrix:matrix,attributes:{color:C.ColorGeometryInstanceAttribute.fromColor(C.Color.fromCssColorString(color))}}));
  }
  const steel='#9b6556',grate='#a69a8f';
  for(let h=0;h<108;h+=9){
    const corners=[[-22,-17],[-10,-17],[-10,-5],[-22,-5]];
    corners.forEach(([x,y],i)=>{
      const [nx,ny]=corners[(i+1)%4],a=vec(x,y,h);
      beam(a,vec(x,y,h+9),.55,steel);beam(a,vec(nx,ny,h),.45,steel);
      beam(a,vec(nx,ny,h+9),.3,steel);beam(vec(x,y,h+9),vec(nx,ny,h),.3,steel);
    });
    if(h%27===0)beam(vec(-11,-6,h+4),vec(-3,-2,h+4),1.5,grate);
  }
  for(let x=-26;x<23;x+=4)beam(vec(x,-22,-1),vec(x,22,-1),4,'#5c5c58');
  scene.primitives.add(new C.Primitive({geometryInstances:beams,appearance:new C.PerInstanceColorAppearance({translucent:false,closed:true}),asynchronous:false,shadows:C.ShadowMode.ENABLED}));
  // Add a textured apron and service road in the local Earth launch frame.
  const concrete=document.createElement('canvas');concrete.width=concrete.height=512;
  const apron=concrete.getContext('2d');
  const concretePixels=apron.createImageData(512,512);
  let seed=6273;
  for(let i=0;i<512*512;i++){
    seed=(Math.imul(seed,1664525)+1013904223)>>>0;
    const x=i%512,y=Math.floor(i/512);
    const road=Math.abs(x-256)<17 || (Math.abs(y-256)<43 && Math.abs(x-256)<46);
    const edge=smooth(Math.min(x,y,511-x,511-y)/120);
    const tone=(road?71:55)+((seed>>>27)*.52+7*Math.sin(x*.11)*Math.cos(y*.09))*edge;
    concretePixels.data.set([73+(tone-73)*edge,73+(tone+(road?1:6)-73)*edge,43+(tone-1-43)*edge,255],i*4);
  }
  apron.putImageData(concretePixels,0,0);
  apron.strokeStyle='#929085';apron.lineWidth=1;apron.setLineDash([6,5]);
  apron.beginPath();apron.moveTo(256,0);apron.lineTo(256,196);apron.moveTo(256,315);apron.lineTo(256,512);apron.stroke();
  const launchGround=scene.primitives.add(new C.Primitive({
    geometryInstances:new C.GeometryInstance({geometry:new C.PlaneGeometry({vertexFormat:C.MaterialAppearance.MaterialSupport.TEXTURED.vertexFormat}),
    modelMatrix:C.Matrix4.multiply(earthFrame,C.Matrix4.fromScale(vec(980,980,1)),new C.Matrix4())}),
    appearance:new C.MaterialAppearance({material:C.Material.fromType('Image',{image:concrete}),flat:true,translucent:false}),
    asynchronous:false,shadows:C.ShadowMode.RECEIVE_ONLY
  }));
  const transitions=document.createElement('canvas');
  transitions.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;opacity:0';
  document.getElementById('scene').append(transitions);
  const dissolve=transitions.getContext('2d');
  let cutTime=-100,lastTime=0,lastPhase=-1,lastCamera='';
  let shownEye,shownTarget;
  const launchOrigin=point(earthFrame,vec(0,0,0)),arrival=point(lunarFrame,vec(0,0,180000));
  let last=performance.now(),report=0,previousQuality='';
  function draw(now){
    try {
    const dt=Math.min(.15,(now-last)/1000);last=now;
    if(controls.playing)controls.time=Math.min(timelineEnd,controls.time+dt*controls.speed);
    const t=controls.time;
    if(t===timelineEnd)controls.playing=false;
    if(previousQuality!==controls.quality){
      previousQuality=controls.quality;
      widget.resolutionScale=({Performance:.65,Balanced:.9,Cinematic:1.15})[previousQuality];
      scene.shadowMap.size=previousQuality==='Cinematic'?2048:1024;
    }
    const local=t>=69,launch=t<29,transit=t>=29&&t<60;
    scene.shadowMap.enabled=local||launch;
    const phase=launch?0:transit?1:local?3:2;
    const jump=Math.abs(t-lastTime)>1;
    if(phase!==lastPhase||jump){
      cutTime=-100;
      if(lastPhase>=0&&!jump&&controls.playing&&transitions.width===widget.canvas.width)cutTime=now;
      shownEye=null;
    }
    lastTime=t;lastPhase=phase;
    launchGround.show=launch&&t<13;
    missionAudio?.update(t,controls.playing,controls.muted,controls.camera);
    scene.skyAtmosphere.show=launch||t<44;scene.skyBox.show=!launch||t>18;
    const separation=smooth((t-20)/7);
    booster.show=launch&&t>=20;upperShader.setUniform('u_separate',t>=20?1:0);lowerShader.setUniform('u_separate',1);
    for(let i=0;i<smoke.length;i++){const s=smoke.get(i),age=t-1.2-i*.095;s.show=launch&&age>0&&age<8;
      if(s.show){const a=i*2.39996,r=age*(4+i%5);s.position=vec(r*Math.cos(a)+age*age*.35,r*Math.sin(a)-age*1.9,.8+age*age*.49);
        s.width=9+age*10;s.height=6+age*6;s.color=C.Color.fromBytes(235,225,212).withAlpha(.90*Math.sin(Math.PI*age/8));}}
    earth.show=!local||Boolean(geo);rocket.show=launch; lander.show=!launch; patch.show=local; moon.show=!local||Boolean(geo);
    if(local&&geo){const scale=(moonRadius-120)/moonRadius;moon.modelMatrix=C.Matrix4.multiplyByUniformScale(C.Matrix4.fromTranslation(mul(moonCenter,1-scale)),scale,new C.Matrix4());}else{moon.modelMatrix=C.Matrix4.clone(C.Matrix4.IDENTITY);}
    let target,eye,up,altitude=null,frame=launch?earthFrame:lunarFrame,offset;
    if(launch){
      const s=clamp((t-3)/26),h=100000*s*s*s;
      const p=vec(18000*s*s*s,0,h+1.18); pose(rocket,earthFrame,p,0,8.5);if(booster.show)pose(booster,earthFrame,add(p,vec(-70*separation,12*separation,-180*separation)),-.15*separation,8.5);
      target=point(earthFrame,add(p,vec(0,0,47)));
      offset=controls.camera==='Surface'?vec(-125,185,-35):controls.camera==='Spacecraft'?vec(-42,45,28):vec(-110+70*s,180+70*s,2+65*s);
      eye=add(target,direction(earthFrame,offset));up=unit(launchOrigin);
      plume.show=t>1.5; plume.alignedAxis=unit(earthSite);plume.position=point(earthFrame,add(p,vec(0,0,t>=20?37.4:-1)));plume.width=16+4*s;plume.height=clamp((t-1.5)/2)*(34+13*s+1.5*Math.sin(31*t));
    }else if(transit){
      const elapsed=clamp((t-29)/31);
      const s=elapsed<.5?.5*Math.pow(2*elapsed,4):1-.5*Math.pow(2*(1-elapsed),4);
      target=mix(point(earthFrame,vec(18000,0,100050)),arrival,s);
      target.z+=Math.sin(Math.PI*s)*4500000;
      const m=C.Matrix4.fromTranslation(target);pose(lander,m,vec(0,0,0),s*.8,landScale);
      const earthView=unit(sub(vec(0,0,0),target)),moonView=unit(sub(moonCenter,target));
      const view=unit(mix(earthView,moonView,smooth((s-.57)/.2)));
      const side=unit(C.Cartesian3.cross(view,vec(0,0,1),new C.Cartesian3()));
      eye=add(sub(target,mul(view,site.span*(controls.camera==='Spacecraft'?1.8:3.5))),mul(side,site.span*.25));
      up=vec(0,0,1);plume.show=false;
    }else{
      const s=clamp((contact-t)/27);
      altitude=t<69?180000*Math.pow(1-smooth((t-60)/9),2)+descentHeight:descentHeight*s*s*s;
      const x=altitude*.18,y=altitude*.08,ground=(elevation(x,y)??base??0)-(base??0);
      const p=vec(x,y,ground+altitude-.102631*landScale);
      reliefMaterial.uniforms.contactPoint.x=(pixel[0]+(x-.10*site.span)/gsd)/width;
      reliefMaterial.uniforms.contactPoint.y=1-(pixel[1]-(y+.07*site.span)/gsd)/height;
      reliefMaterial.uniforms.contactStrength=.42*(1-smooth(altitude/(site.span*.55)));
      // The model's pad centers lie on its cardinal axes. Bring the lowest
      // rendered pad to the sampled surface without moving the mission XY.
      const padHeading=site.theta*Math.PI/180;
      let lift=0;
      if(local&&base!==null&&altitude<site.span){
        const distanceX=site.spanX*2.91/6.427,distanceY=site.spanY*2.91/6.427;
        for(const [dx,dy] of [[distanceX,0],[-distanceX,0],[0,distanceY],[0,-distanceY]]){
          const sx=dx*Math.cos(padHeading)-dy*Math.sin(padHeading);
          const sy=dx*Math.sin(padHeading)+dy*Math.cos(padHeading);
          const padGround=elevation(x+sx,y+sy);
          if(padGround!==null)lift=Math.max(lift,padGround-base-ground);
        }
        p.z+=lift*(1-smooth(altitude/site.span));
      }
      if(t>=contact){
        touchdown={pixel:site.pixel,heading:site.theta,east:p.x,north:p.y,demElevation:base,terrain:base===null?'plane':'dem'};
      }
      const contactFrame=C.Matrix4.clone(lunarFrame);
      if(local&&base!==null&&altitude<site.span){
        const d=site.span/2,heights=[elevation(d,0),elevation(-d,0),elevation(0,d),elevation(0,-d)];
        if(heights.every(Number.isFinite)){
          const w=.42*(1-smooth(altitude/site.span)),dx=w*(heights[0]-heights[1])/(2*d),dy=w*(heights[2]-heights[3])/(2*d);
          const n=unit(vec(-dx,-dy,1)),u=unit(vec(1,0,dx)),v=C.Cartesian3.cross(n,u,new C.Cartesian3());
          const rot=new C.Matrix3(u.x,v.x,n.x,u.y,v.y,n.y,u.z,v.z,n.z);
          const at=point(lunarFrame,p);
          C.Matrix4.multiply(lunarFrame,C.Matrix4.fromRotationTranslation(rot),contactFrame);
          C.Matrix4.setTranslation(contactFrame,at,contactFrame);
          pose(lander,contactFrame,vec(0,0,0),site.theta*Math.PI/180,landScale);
        }else pose(lander,lunarFrame,p,site.theta*Math.PI/180,landScale);
      }else pose(lander,lunarFrame,p,site.theta*Math.PI/180,landScale);
      target=point(lunarFrame,add(p,vec(0,0,2.4*landScale)));
      const distance=site.span;
      offset=controls.camera==='Surface'?vec(-1.6*distance,1.65*distance,Math.max(-altitude+distance*.05,-distance)):controls.camera==='Spacecraft'?vec(-1.15*distance,1.35*distance,.62*distance):vec(distance*(1.7+.6*s),-distance*(2.0+.4*s),distance*(.75+4*s));
      eye=controls.camera==='Surface'&&local?point(lunarFrame,vec(-distance*2.8,distance*2.4,(elevation(-distance*2.8,distance*2.4)??base??0)-(base??0)+distance*.25)):add(target,direction(lunarFrame,offset));up=unit(surface);
      plume.show=t<95.9 && altitude>.002 && altitude<1500;plume.alignedAxis=unit(surface);plume.position=point(lunarFrame,add(p,vec(0,0,.54*landScale)));
      plume.width=(1.15+.05*Math.sin(t*61))*landScale;plume.height=Math.min(2.9*landScale,altitude+.5*landScale)*(1-smooth((t-94.9)/1));
    }
    if(t>=60&&!local){
      const u=smooth((t-60)/9);
      const range=geo?moonRadius*2.4*Math.pow(.014,u):moonRadius*2.4;
      eye=point(lunarFrame,vec(-range*.22,range*.18,range));
      target=geo?point(lunarFrame,vec(0,0,0)):moonCenter;
      up=direction(lunarFrame,vec(0,1,0));
    }
    dust.show=local&&altitude<site.span*1.4&&t<97.5;
    if(dust.show)for(let i=0;i<dust.length;i++){
      const d=dust.get(i); d.show=i<({Performance:48,Balanced:120,Cinematic:240})[controls.quality];
      if(d.show){const phase=(t*(.65+.15*Math.sin(i*12.7))+i*.61803)%1, angle=i*2.39996+Math.sin(i*31.7)*.4,r=(phase*4+.13)*site.span;
        d.position=vec(Math.cos(angle)*r+(altitude??0)*.18,Math.sin(angle)*r,Math.sin(phase*Math.PI)*site.span*.09);
        d.color=C.Color.fromBytes(178,171,158,Math.round(74*(1-phase)*clamp(97.5-t)));d.pixelSize=1.1+(1-phase)*1.3;}
    }
    streaks.show=local&&altitude<site.span*1.8&&t<97.4;
    if(streaks.show)for(let i=0;i<streaks.length;i++){
      const streak=streaks.get(i);streak.show=i<({Performance:16,Balanced:32,Cinematic:60})[controls.quality];
      if(streak.show){
        const progress=(i*.618+t*.9)%1,angle=i*2.4,range=(.14+progress*2.8)*site.span;
        const x=Math.cos(angle)*range,y=Math.sin(angle)*range;
        const ground=(elevation(x,y)??base??0)-(base??0);
        streak.position=vec(x,y,ground+site.span*(.025+.12*Math.sin(Math.PI*progress)));
        streak.width=site.span*(.25+progress); streak.height=site.span*(.04+.09*progress);
        streak.color=C.Color.WHITE.withAlpha(.35*(1-progress)*clamp(97.4-t)*clamp(1-altitude/(site.span*1.8)));
      }
    }
    if(controls.camera==='Orbital'&&local){
      const angle=(t-69)*.041+.92;
      eye=add(target,direction(lunarFrame,vec(3.8*site.span*Math.cos(angle),3.8*site.span*Math.sin(angle),site.span*(1.9+altitude/site.span*.13))));
    }else if(controls.camera==='Orbital'&&transit){
      eye=mix(eye,add(target,vec(1.4*site.span,2.8*site.span,1.5*site.span)),.65);
    }
    if(!shownEye||jump){shownEye=eye;shownTarget=target;}else{
      const response=controls.camera===lastCamera?12:6;
      const damping=1-Math.exp(-response*dt);
      shownEye=mix(shownEye,eye,damping);shownTarget=mix(shownTarget,target,damping);
    }
    lastCamera=controls.camera;
    eye=shownEye;target=shownTarget;
    const forward=unit(sub(target,eye)),right=unit(C.Cartesian3.cross(forward,up,new C.Cartesian3()));
    widget.camera.setView({destination:eye,orientation:{direction:forward,up:unit(C.Cartesian3.cross(right,forward,new C.Cartesian3()))}});
    const cutAlpha=1-smooth((now-cutTime)/650);
    transitions.style.opacity=String(cutAlpha);
    widget.resize();widget.render();
    const untilCut=(launch?29:transit?60:local?Infinity:69)-t;
    if(controls.playing&&untilCut<.65 && cutAlpha===0){
      if(transitions.width!==widget.canvas.width||transitions.height!==widget.canvas.height){
        transitions.width=widget.canvas.width;transitions.height=widget.canvas.height;
      }
      dissolve.drawImage(widget.canvas,0,0);
    }
    if(rocket.ready&&now-report>120){emit('clock',{time:t,playing:controls.playing,terrain:base===null?'Scaled image plane':'DEM surface'});report=now;}
    requestAnimationFrame(draw);
    }catch(e){emit('error',{message:e.message});}
  }
  requestAnimationFrame(draw);
}
window.addEventListener('message',e=>{
 if(e.origin!==location.origin||e.source!==parent||!e.data?.odyssey)return;
 if(e.data.site&&!started){started=true;start(e.data.site).catch(error=>emit('error',{message:error.message}));}
 if(e.data.controls){
   Object.assign(controls,e.data.controls);
   if(e.data.controls.muted===false){
     try{missionAudio??=createMissionAudio();void missionAudio.context.resume().catch(()=>{});}
     catch{emit('audio-unavailable');}
   }
 }
});
emit('loaded');
