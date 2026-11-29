(() => {
  const maxBytes=2*1024*1024;
  const formats=Object.freeze({
    'application/pdf':{ext:'pdf',magic:[37,80,68,70,45]},
    'image/png':{ext:'png',magic:[137,80,78,71,13,10,26,10]},
    'image/jpeg':{ext:'jpg',magic:[255,216,255]}
  });
  const accept=Object.keys(formats).join(',');
  async function validateAttachment(file){
    if(!file?.size) throw new RangeError('The attachment is empty.');
    if(file.size>maxBytes) throw new RangeError('Choose an attachment up to 2 MB.');
    if(!Object.hasOwn(formats,file.type)) throw new RangeError('Choose a PDF, PNG or JPEG attachment.');
    const {magic}=formats[file.type];
    const prefix=new Uint8Array(await file.slice(0,magic.length).arrayBuffer());
    if(!magic.every((byte,i)=>prefix[i]===byte)) throw new RangeError('The file contents do not match its format.');
    return file.slice(0,file.size,file.type);
  }
  const storeName='leave-files';
  const supported=()=>Boolean(globalThis.indexedDB);
  const fileError=message=>Object.assign(new Error(message),{code:'attachment_error'});
  function open(){
    return new Promise((resolve,reject)=>{
      if(!supported()){reject(fileError('This browser does not support local attachment storage.'));return}
      const request=indexedDB.open('performance-navigator-demo-attachments',1);
      let blocked=false;
      request.onupgradeneeded=()=>request.result.createObjectStore(storeName);
      request.onsuccess=()=>{if(blocked)request.result.close();else resolve(request.result)};
      request.onerror=()=>reject(fileError('Could not open local attachment storage.'));
      request.onblocked=()=>{blocked=true;reject(fileError('Close other Performance Navigator tabs and try again.'))};
    });
  }
  async function use(mode,operation){
    const db=await open();
    try{
      return await new Promise((resolve,reject)=>{
        const tx=db.transaction(storeName,mode),request=operation(tx.objectStore(storeName));
        tx.oncomplete=()=>resolve(request.result);
        tx.onabort=()=>reject(fileError(mode==='readonly'?'Could not read the local attachment.':'Could not update local attachments. Check browser storage and try again.'));
      });
    }finally{db.close()}
  }
  const api=Object.freeze({
    accept,supported,validateAttachment,
    filename:blob=>`leave-attachment.${formats[blob.type]?.ext??'bin'}`,
    put:(person,booking,blob)=>use('readwrite',files=>files.add(blob,[person,booking])),
    get:(person,booking)=>use('readonly',files=>files.get([person,booking])),
    remove:(person,booking)=>use('readwrite',files=>files.delete([person,booking]))
  });
  if(typeof module==='object'&&module.exports)module.exports=api;
  else globalThis.NavigatorLeaveAttachments=api;
})();
