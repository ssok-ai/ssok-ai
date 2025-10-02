(function(){
  const LS_KEY_PREFIX = 'popup_notice_dismissed_until_';

  function getCookie(name){
    const v = document.cookie.match('(^|;)\\s*' + name + '\\s*=\\s*([^;]+)');
    return v ? v.pop() : null;
  }

  function setCookie(name, value, days){
    const d = new Date();
    d.setTime(d.getTime() + (days*24*60*60*1000));
    document.cookie = name + '=' + value + ';expires=' + d.toUTCString() + ';path=/';
  }

  function hasOptOutForWeek(noticeId){
    // 우선 localStorage 확인
    try{
      const key = LS_KEY_PREFIX + String(noticeId);
      const until = localStorage.getItem(key);
      if (until && Number(until) > Date.now()) return true;
    }catch(e){}
    // 쿠키 백업
    const cookie = getCookie(LS_KEY_PREFIX + String(noticeId));
    return cookie && Number(cookie) > Date.now();
  }

  function setOptOutForWeek(noticeId){
    const untilTs = Date.now() + 7*24*60*60*1000; // 7days
    try{
      localStorage.setItem(LS_KEY_PREFIX + String(noticeId), String(untilTs));
    }catch(e){}
    setCookie(LS_KEY_PREFIX + String(noticeId), String(untilTs), 7);
  }

  function createPopup(notice){
    const overlay = document.createElement('div');
    overlay.className = 'fixed inset-0 z-[70] flex items-center justify-center p-4';
    overlay.style.cssText = 'animation: fadeIn 0.2s ease-out; backdrop-filter: blur(4px);';
    overlay.innerHTML = '<div class="absolute inset-0 bg-black/60" data-close="1"></div>';

    const card = document.createElement('div');
    card.className = 'relative w-full max-w-lg max-h-[90vh] flex flex-col bg-white rounded-2xl shadow-2xl overflow-hidden';
    card.style.cssText = 'animation: slideUp 0.3s ease-out;';
    
    const header = document.createElement('div');
    header.className = 'px-6 py-4 flex items-center justify-between border-b border-gray-100 bg-gradient-to-r from-orange-50 to-white flex-shrink-0';
    header.innerHTML = `
      <div class="flex items-center gap-3">
        <div class="w-10 h-10 rounded-full bg-gradient-to-br from-orange-500 to-orange-600 flex items-center justify-center shadow-lg">
          <i class="fas fa-bullhorn text-white text-sm"></i>
        </div>
        <h3 class="text-lg font-bold text-gray-900">${notice.title || '공지사항'}</h3>
      </div>
      <button class="w-8 h-8 flex items-center justify-center rounded-full hover:bg-gray-100 text-gray-400 hover:text-gray-600 transition-all" aria-label="close" data-close="1">
        <i class="fas fa-times"></i>
      </button>
    `;

    const body = document.createElement('div');
    body.className = 'p-6 bg-white overflow-y-auto flex-1';
    body.style.cssText = 'scrollbar-width: thin; scrollbar-color: #ffa500 #f5f5f5;';
    
    const content = document.createElement('div');
    content.className = 'prose prose-sm max-w-none';
    content.style.cssText = 'color: #374151; line-height: 1.7;';
    
    if (notice.image_url){
      const imgWrapper = document.createElement('div');
      imgWrapper.className = 'mb-4 rounded-xl overflow-hidden shadow-md';
      const img = document.createElement('img');
      img.src = notice.image_url;
      img.alt = 'notice image';
      img.className = 'w-full h-auto';
      img.style.cssText = 'max-height: 400px; object-fit: cover;';
      imgWrapper.appendChild(img);
      body.appendChild(imgWrapper);
    }
    
    content.innerHTML = (notice.content || '');
    body.appendChild(content);

    const footer = document.createElement('div');
    footer.className = 'px-6 py-4 bg-gray-50 border-t border-gray-100 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 flex-shrink-0';
    
    const left = document.createElement('button');
    left.className = 'flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-medium text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-all';
    left.innerHTML = '<i class="far fa-calendar-times"></i><span>일주일간 보지 않기</span>';
    left.addEventListener('click', function(){
      setOptOutForWeek(notice.id);
      overlay.style.animation = 'fadeOut 0.2s ease-out';
      setTimeout(() => document.body.removeChild(overlay), 200);
    });
    
    const right = document.createElement('button');
    right.className = 'flex items-center justify-center gap-2 px-6 py-2.5 text-sm font-semibold text-white rounded-lg transition-all shadow-md hover:shadow-lg';
    right.style.cssText = 'background: linear-gradient(135deg, #ff5106 0%, #e04503 100%);';
    right.innerHTML = '<span>확인</span><i class="fas fa-check"></i>';
    right.addEventListener('click', function(){
      overlay.style.animation = 'fadeOut 0.2s ease-out';
      setTimeout(() => document.body.removeChild(overlay), 200);
    });

    footer.appendChild(left);
    footer.appendChild(right);

    card.appendChild(header);
    card.appendChild(body);
    card.appendChild(footer);

    overlay.appendChild(card);
    overlay.addEventListener('click', function(e){
      if (e.target && e.target.getAttribute('data-close') === '1'){
        overlay.style.animation = 'fadeOut 0.2s ease-out';
        setTimeout(() => document.body.removeChild(overlay), 200);
      }
    });
    
    return overlay;
  }

  async function fetchActiveNotices(){
    try{
      const res = await fetch('/api/popup-notices/active?limit=3', { credentials: 'same-origin' });
      const data = await res.json();
      if (!res.ok || !data.success) return [];
      return Array.isArray(data.notices) ? data.notices : [];
    }catch(e){
      return [];
    }
  }

  async function init(){
    const notices = await fetchActiveNotices();
    if (!notices || !notices.length) return;
    for (const n of notices){
      if (!n || !n.id) continue;
      if (hasOptOutForWeek(n.id)) continue;
      const popup = createPopup(n);
      document.body.appendChild(popup);
      break; // 한 번에 하나만 노출 (원하면 제거)
    }
  }

  if (document.readyState === 'loading'){
    document.addEventListener('DOMContentLoaded', init);
  }else{
    init();
  }
})();


