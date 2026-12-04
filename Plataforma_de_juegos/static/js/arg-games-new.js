(() => {
  const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>[...r.querySelectorAll(s)];
  document.addEventListener('DOMContentLoaded',()=>{
    const login=$('#panel-login'), register=$('#panel-register');
    const tabLogin=$('#tab-login'), tabRegister=$('#tab-register');
    const roleSelector=$('#role-selector');
    function tab(which){
      if(!login||!register)return;
      const isLogin=which==='login';
      login.classList.toggle('hidden',!isLogin);
      register.classList.toggle('hidden',isLogin);
      roleSelector?.classList.toggle('hidden',!isLogin);
      [[tabLogin,isLogin],[tabRegister,!isLogin]].forEach(([button,selected])=>{
        if(!button)return;
        button.setAttribute('aria-selected',String(selected));
        button.tabIndex=selected?0:-1;
        button.classList.toggle('bg-dark-surface-container-lowest',selected);
        button.classList.toggle('text-dark-tertiary',selected);
        button.classList.toggle('shadow-sm',selected);
        button.classList.toggle('text-dark-on-surface-variant',!selected);
        button.classList.toggle('hover:text-dark-on-surface',!selected);
      });
    }
    const form=$('#panel-register'), extra=$('#register-extra-field'), extraInput=$('#register-extra-input');
    const nameField=$('#register-name-field'), nameInput=$('#register-name'), submit=$('#register-submit-btn');
    const roleInput=$('#register-account-type');
    let role=form?.dataset.initialRole||'usuario';
    const setQueryParam=(key,value)=>{const url=new URL(window.location.href);url.searchParams.set(key,value);window.history.replaceState(null,'',url.toString());};
    function selectRole(card,persist){
      role=card.dataset.role==='desarrollador'?'desarrollador':'usuario';
      const developer=role==='desarrollador';
      $$('.role-card').forEach(c=>{
        const selected=c===card;
        c.setAttribute('aria-checked',String(selected));
        c.classList.toggle('border-2',selected);
        c.classList.toggle('border',!selected);
        c.classList.toggle('border-dark-primary',selected);
        c.classList.toggle('border-dark-outline-variant',!selected);
        c.classList.toggle('hover:border-dark-primary',!selected);
        c.classList.toggle('hover:bg-dark-surface-container-low',!selected);
        $('.material-symbols-outlined',c)?.classList.toggle('text-dark-tertiary',selected);
        $('.material-symbols-outlined',c)?.classList.toggle('text-dark-on-surface-variant',!selected);
        $('.role-dot',c)?.classList.toggle('bg-dark-primary',selected);
        $('.role-dot',c)?.classList.toggle('bg-transparent',!selected);
        $('.font-label',c)?.classList.toggle('text-dark-tertiary',selected);
        $('.font-label',c)?.classList.toggle('text-dark-on-surface',!selected);
      });
      extra?.classList.toggle('hidden',!developer);
      nameField?.classList.toggle('hidden',developer);
      if(nameInput){nameInput.required=!developer;nameInput.disabled=developer;}
      if(extraInput)extraInput.required=developer;
      if(roleInput)roleInput.value=role;
      if(form)form.action=developer?form.dataset.developerAction:form.dataset.userAction;
      if(submit){const span=$('span',submit);if(span)span.textContent=developer?'Crear cuenta de Desarrollador':'Crear cuenta de Usuario';}
      if(persist){
        setQueryParam('role',role);
        if(register&&!register.classList.contains('hidden'))setQueryParam('tab',developer?'regDev':'regUser');
      }
    }
    $$('.role-card').forEach(card=>card.addEventListener('click',()=>selectRole(card,true)));
    const initialTab=new URLSearchParams(window.location.search).get('tab');
    tab(['register','regUser','regDev'].includes(initialTab)?'register':'login');
    const initialRoleCard=$(`[data-role="${role}"]`);
    if(initialRoleCard)selectRole(initialRoleCard,false);
    tabLogin?.addEventListener('click',()=>{tab('login');setQueryParam('tab','login');});
    tabRegister?.addEventListener('click',()=>{
      const switchingFromLogin=login&&!login.classList.contains('hidden');
      if(switchingFromLogin){
        const userCard=$('[data-role="usuario"]');
        if(userCard)selectRole(userCard,false);
        setQueryParam('role','usuario');
        setQueryParam('tab','regUser');
      }else{
        setQueryParam('tab',role==='desarrollador'?'regDev':'regUser');
      }
      tab('register');
    });
    $$('.toggle-pw').forEach(btn=>btn.addEventListener('click',()=>{const input=btn.parentElement.querySelector('input');if(input)input.type=input.type==='password'?'text':'password';}));
    const search=$('#game-search'), category=$('#category-filter'), sort=$('#sort-games'), grid=$('#game-grid');
    function filter(){if(!grid)return;const q=(search?.value||'').toLowerCase().trim(),cat=(category?.value||'').toLowerCase();let visible=0;$$('.game-card',grid).forEach(card=>{const ok=(!q||(card.dataset.title||'').includes(q))&&(!cat||(card.dataset.category||'')===cat);card.classList.toggle('hidden',!ok);if(ok)visible++;});const count=$('#catalog-count');if(count)count.textContent=visible+' títulos disponibles';$('#no-games-found')?.classList.toggle('hidden',visible!==0);}
    search?.addEventListener('input',filter);category?.addEventListener('change',filter);
    sort?.addEventListener('change',()=>{if(!grid)return;const cards=$$('.game-card',grid);const key=sort.value;cards.sort((a,b)=>key==='price-low'?Number(a.dataset.price)-Number(b.dataset.price):key==='price-high'?Number(b.dataset.price)-Number(a.dataset.price):key==='rating'?Number(b.dataset.rating)-Number(a.dataset.rating):0).forEach(c=>grid.appendChild(c));filter();});
    $$('[data-copy]').forEach(btn=>btn.addEventListener('click',async()=>{const value=btn.dataset.copy||'';try{await navigator.clipboard.writeText(value);const old=btn.textContent;btn.textContent='Copiada';setTimeout(()=>btn.textContent=old,1400);}catch{window.prompt('Copiá tu clave:',value);}}));
  });
})();