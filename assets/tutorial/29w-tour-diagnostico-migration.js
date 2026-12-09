/* Revisión diagnóstica 2: las numeraciones y objetivos cambiaron. */
(function(){'use strict';
 const marker='prisma-tour-diagnostico-v2';
 try{if(localStorage.getItem(marker)==='1')return;
 for(const key of ['prisma-tour-author-v1','prisma-tour-layout-v1']){
  const raw=localStorage.getItem(key);if(!raw)continue;const data=JSON.parse(raw);if(!data||typeof data!=='object'||Array.isArray(data))continue;
  const removed={};for(const k of Object.keys(data)){if(/^(energia|detector|decision):/.test(k)){removed[k]=data[k];delete data[k];}}
  if(Object.keys(removed).length){localStorage.setItem(key+'-backup-diagnostico-v1',JSON.stringify(removed));localStorage.setItem(key,JSON.stringify(data));}
 }
 localStorage.setItem(marker,'1');}catch(e){console.warn('Prisma: no se pudo migrar la configuración de diagnóstico.',e);}
})();
