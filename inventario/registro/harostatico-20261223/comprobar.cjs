const {chromium,devices,expect}=require(require.resolve('@playwright/test',{paths:[process.cwd()+'/frontend']}))
const assert=require('node:assert/strict')
const fs=require('node:fs'),crypto=require('node:crypto')
const dir=fs.mkdtempSync(require('node:path').join(require('node:os').tmpdir(),'oniel-haro-')),base='https://oniel.vercel.app'
console.log(dir)
const md=b=>crypto.createHash('sha256').update(b).digest('hex')
;(async()=>{
 const b=await chromium.launch()
 try{
  for(const [name,d] of Object.entries({movil:{...devices['Pixel 7']},escritorio:{...devices['Desktop Chrome'],viewport:{width:1440,height:900}}})){
   const ctx=await b.newContext({...d,locale:'es-ES',timezoneId:'Europe/Madrid',serviceWorkers:'block'})
   const page=await ctx.newPage()
   const out=dir+'/'+name
   const resultados=[],assets={},errores=[]
   const seen=new Set()
   const pendientes=[]
   await ctx.route('**/*',r=>{
    const u=new URL(r.request().url())
    if(u.pathname==='/healthz'||u.pathname.startsWith('/api/')||u.hostname.endsWith('onrender.com'))return r.abort()
    return r.continue()
   })
   page.on('pageerror',err=>errores.push(err.name))
   page.on('response',res=>{
    const u=new URL(res.url())
    if(u.origin!==base||!u.pathname.startsWith('/data/')||!u.pathname.endsWith('.json')||!res.ok())return
    const f=u.pathname.slice(6)
    if(!/^[a-zA-Z0-9._/-]+$/.test(f)||f.includes('..')||seen.has(f))return
    seen.add(f)
    pendientes.push(res.body().then(x=>{assets[f]=md(x)}).catch(()=>{seen.delete(f)}))
   })
   const visit=async(path,id)=>{
    const start=Date.now()
    const res=await page.goto(base+path,{waitUntil:'domcontentloaded',timeout:85000})
    assert(res.ok())
    const elem=page.getByTestId(id)
    await expect(elem).toBeVisible({timeout:60000})
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1))
    resultados.push({path,ms:Date.now()-start})
    return elem
   }
   await visit('/linea/logrono-miranda','esquema')
   for(const node of ['logrono','haro','aguja-haro-miranda','miranda-de-ebro'])await expect(page.getByTestId('esquema-nodo-'+node)).toBeVisible({timeout:25000})
   await page.screenshot({path:out+'-esquema.png'})
      for(const destino of ['logrono-miranda:logrono:haro','logrono-miranda:haro:aguja-haro-miranda','burgos-miranda-vitoria:aguja-haro-miranda:miranda-de-ebro']){
        await visit('/tramo/'+destino,'detalle-tramo')
        const detalle=page.getByTestId('mas-detalle')
        if(await detalle.getAttribute('open')===null)await detalle.locator('summary').click()
        const cortes=page.getByTestId('interrupcion-anterior').filter({hasText:'vía de Haro'})
        if(destino.startsWith('burgos-')){await expect(cortes).toHaveCount(0);continue}
        await expect(cortes).toHaveCount(2)
        for(const fecha of ['23 de noviembre de 2026','14 de diciembre de 2026']){
          const caso=cortes.filter({hasText:'La circulación se reanudó el '+fecha})
          await expect(caso).toHaveCount(1)
          await expect(caso).toContainText('00437')
          await expect(caso).toContainText('00438')
          await expect(caso.locator('.senal.roja')).toHaveCount(0)
        }
        await cortes.first().scrollIntoViewIfNeeded()
        await page.screenshot({path:out+'-cortes-'+destino.split(':')[1]+'.png'})
      }
   await Promise.all(pendientes)
   for(const file of ['index.json','coverage.json','lines/logrono-miranda.json','segments/logrono-miranda--haro--aguja-haro-miranda.json','segments/logrono-miranda--logrono--haro.json']){
    assert(assets[file],file)
    assert.equal(assets[file],md(fs.readFileSync('frontend/public/data/'+file)),file)
   }
   assert.deepEqual(errores,[])
   const acta={modo:'solo instantánea sin conexión a la API',sha:'241d2a05c440415260ad55db0465615ac835811b',origen:base,hora:new Date().toISOString(),name,resultados,assets}
   fs.writeFileSync(out+'.json',JSON.stringify(acta,null,2))
   console.log(name,resultados.length,Object.keys(assets).length)
   await ctx.close()
  }
 }finally{await b.close()}
})().catch(err=>{console.error(err.message.replace(/https?:\/\/[^\s]+/g,'URL').slice(0,320));process.exitCode=1})
