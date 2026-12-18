const fs=require("fs"),vm=require("vm"),assert=require('assert');
for(const file of process.argv.slice(2)){
 const html=fs.readFileSync(file,"utf8"),nodes={};
 for(const [,id,value] of html.matchAll(/id="(\w+)"([^>]*)/g)){
 nodes[id]={value:value.match(/value="([^"]+)/)?.[1],options:[],selectedIndex:0,add(o){this.options.push(o);this.value??=o.value}}}
 const form={};
 const ctx={document:{getElementById:k=>nodes[k],querySelector:()=>form},Option:function(k,v){this.value=v}};
 vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],ctx);
 for(const e of Object.values(nodes)){
 if(e.onchange)for(let i=0;i<(e.options.length||3);i++){e.selectedIndex=i;e.value=e.options[i]?.value||'test';e.onchange()}
 if(e.oninput)e.oninput();
 }
 if(nodes.q){
 assert(nodes.answer.innerHTML.includes('200')&&nodes.answer.innerHTML.includes('100'));
 nodes.q.value="visits by payer except north";form.onsubmit({preventDefault(){}});assert(nodes.answer.textContent.includes('Unsupported'));
 nodes.example.onclick();assert(nodes.answer.innerHTML.includes('11.00%'));
 }
 assert(!JSON.stringify(nodes).includes('NaN'));console.log(file,'passed')
}
