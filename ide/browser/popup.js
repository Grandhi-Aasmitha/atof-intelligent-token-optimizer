'use strict';
const $=id=>document.getElementById(id);
function selectPort(value){
 const port=Number(value);
 if(!Number.isInteger(port)||port<1||port>65535)return false;
 const origin='http://127.0.0.1:'+port;
 $('port').value=String(port);$('ask').href=origin+'/browser';$('details').href=origin+'/health';
 $('status').textContent='Selected loopback port '+port+' (connection not checked).';
 return true;
}
try{selectPort(localStorage.getItem('atof.runtimePort')||8080);}catch(_){selectPort(8080);}
$('save').addEventListener('click',()=>{
 if(!selectPort($('port').value)){$('status').textContent='Enter a valid port from 1 to 65535.';return;}
 try{localStorage.setItem('atof.runtimePort',$('port').value);}catch(_){}
});
