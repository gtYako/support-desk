const base='/api'; let refreshPromise;
const fieldNames={subject:'Тема',description:'Описание',category:'Категория',priority:'Приоритет',status:'Статус',assignee:'Исполнитель',response_due:'Срок реакции',text:'Комментарий',username:'Логин',password:'Пароль',non_field_errors:'Ошибка'};
function errorMessage(data,status){
  if(typeof data.detail==='string') {
    if(status===401) return 'Неверный логин или пароль либо сеанс истёк.';
    if(status===404) return 'Обращение не найдено или недоступно.';
    return data.detail;
  }
  if(status>=500) return 'Ошибка сервера. Попробуйте позже.';
  const messages=Object.entries(data).map(([field,value]) => `${fieldNames[field] || 'Ошибка'}: ${Array.isArray(value)?value.join(' '):value}`);
  return messages.join('; ') || 'Не удалось выполнить запрос.';
}
export function clearAuth(){localStorage.removeItem('access');localStorage.removeItem('refresh')}
export async function api(path, options={}, retry=true){
  const headers={...options.headers}; const token=localStorage.getItem('access'); if(token && path!=='/token/') headers.Authorization='Bearer '+token; if(options.body) headers['Content-Type']='application/json';
  let r; try{r=await fetch(base+path,{...options,headers})}catch{throw new Error('Нет связи с сервером')}
  if(r.status===401 && retry && localStorage.getItem('refresh')){
    if(!refreshPromise) refreshPromise=fetch(base+'/token/refresh/',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({refresh:localStorage.getItem('refresh')})}).then(async res=>{if(!res.ok) throw new Error('Сеанс истёк'); const d=await res.json();localStorage.setItem('access',d.access);localStorage.setItem('refresh',d.refresh)}).finally(()=>{refreshPromise=null});
    try{await refreshPromise;return api(path,options,false)}catch{clearAuth();window.dispatchEvent(new Event('session-expired'));throw new Error('Сеанс истёк. Войдите снова.')}
  }
  const d=await r.json().catch(()=>({})); if(!r.ok) throw new Error(errorMessage(d,r.status)); return d
}
export function send(path,method,data){return api(path,{method,body:JSON.stringify(data)})}
