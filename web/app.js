"use strict";
const $ = selector => document.querySelector(selector);
const app = $("#app");
const modal = $("#modal");
const esc = value => String(value ?? "").replace(/[&<>"']/g, char=>({
  "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
}[char]));
const state = {
  lang: new URLSearchParams(location.search).get("lang")==="en" ? "en" : "zh",
  user:null, csrf:null, config:null, page:"write", mode:"minutes", text:"",
  job:null, history:[], busy:false, preview:"minutes", adminPage:1, search:""
};
const modes = {
  minutes:["会议纪要","Minutes","note"],
  tasks:["行动清单","Actions","check"],
  email:["跟进邮件","Email","mail"]
};
const names = {free:"免费版",pro:"专业版"};
const sample = "春季新品项目例会\n首页视觉方案已通过，首批上线三款春季新品。\n小林负责周三前提交商品图。\n陈老师周五跟进首批用户反馈。\n第二批新品的上线日期待确认。";
const icons = {
  arrow:'<path d="M4 12h16m-7-7 7 7-7 7"/>',
  gift:'<path d="M3 8h18v4H3zM5 12v9h14v-9M12 8v13M12 8C11 4 9 2 7 3S5 8 12 8ZM12 8c1-4 3-6 5-5s2 5-5 5z"/>',
  note:'<path d="M14 3H5v18h14V8zM14 3v5h5M9 12h6m-6 4h4"/>',
  check:'<path d="m5 6 1 1 3-3m3 2h7M5 12l1 1 3-3m3 2h7M5 18l1 1 3-3m3 2h7"/>',
  mail:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m4 7 8 6 8-6"/>',
  sparkle:'<path d="m11 4-2.3 6.7L2 13l6.7 2.3L11 22l2.3-6.7L20 13l-6.7-2.3zM19 2v6m-3-3h6"/>',
  history:'<path d="M3 12a9 9 0 1 0 3-6.7L3 8m0-5v5h5M12 7v5l4 2"/>',
  wallet:'<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 10h18m-14 5h3"/>',
  admin:'<path d="M4 19h16m-14-4V9m6 6V4m6 11v-4"/>',
  close:'<path d="m6 6 12 12M6 18 18 6"/>',
  copy:'<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M4 15V3h12"/>',
  download:'<path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>',
  tick:'<path d="m5 12 5 5 9-10"/>',
  lock:'<rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 4v3"/>',
  exit:'<path d="M11 4H4v16h7m-1-8h11m-4-4 4 4-4 4"/>',
  globe:'<circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>',
  bin:'<path d="M4 6h16M6 6l1 15h10l1-15M9 6V3h6v3m-5 4v7m4-7v7"/>'
};
const icon = key => `<svg aria-hidden="true" viewBox="0 0 24 24">${icons[key]}</svg>`;
const logo = `<button class="logo plain" data-act="home"><img width="37" height="37" src="/static/mark.svg" alt="">叠笺 <span>Foldnote</span></button>`;
const t = (zh,en) => state.lang==="en"?en:zh;
const when = stamp => new Date(stamp*1000).toLocaleString("zh-CN",{year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hour12:false});
const price = cents => "¥"+(cents/100).toLocaleString("zh-CN");

let notification;
function toast(message) {
  const box=$("#notice");
  box.hidden=false;
  box.textContent=message;
  clearTimeout(notification);
  notification=setTimeout(()=>box.hidden=true,3500);
}

async function api(url,body) {
  const options = {credentials:"same-origin", headers:{"X-App-Request":"foldnote"}};
  if(body!==undefined) {
    options.method="POST";
    options.headers["Content-Type"]="application/json";
    if(state.csrf) options.headers["X-CSRF-Token"]=state.csrf;
    options.body=JSON.stringify(body);
  }
  const response=await fetch("/api/"+url,options);
  const data=await response.json().catch(()=>({}));
  if(!response.ok) {
    if(response.status===401 && state.user && url!=="login") clearSession();
    throw new Error(data.detail || "暂时无法访问，请稍后重试。");
  }
  return data;
}

function clearSession() {
  entitlements.reset();
  Object.assign(state,{user:null,csrf:null,text:"",job:null,history:[],page:"write",busy:false,search:"",adminPage:1});
  modal.close();
  modal.innerHTML="";
  landing();
}

const previewRows = {
 minutes:[
   ["核心要点","Key decision","首页视觉方案已通过，首批上线三款新品。","The homepage design is approved for three new products."],
   ["行动清单","Next steps","小林 · 周三前提交商品图","Lin · Send product shots by Wednesday"],
   ["","", "陈老师 · 周五跟进首批用户反馈","Chen · Review user feedback on Friday"]
 ],
 tasks:[
   ["本周待办","This week","小林 · 周三前提交商品图","Lin · Send product shots by Wednesday"],
   ["","","陈老师 · 周五跟进首批用户反馈","Chen · Review user feedback on Friday"],
   ["待确认","Open question","第二批新品的上线日期","When should the second batch launch?"]
 ],
 email:[
   ["主题","Subject","春季新品 · 项目进度同步","Spring collection · Project update"],
   ["正文","Message","大家好，首页视觉方案已通过。","Hi team, the homepage is approved."],
   ["","","请小林周三前提交商品图，谢谢！","Lin, please send product shots by Wednesday. Thanks!"]
 ]
};

function preview() {
  const mode=state.preview;
  return `<div class="preview-tabs" aria-label="${t("切换示例","Switch example")}">
   ${Object.entries(modes).map(([key,[zh,en]])=>`<button class="plain ${mode===key?"on":""}" data-act="preview" data-key="${key}" aria-pressed="${mode===key}">${t(zh,en)}</button>`).join("")}
  </div>
  <div class="sheet">
   <div class="sheet-top"><span>${icon("note")} ${t("春季新品项目例会","Spring collection sync")}</span><small>04 / 08</small></div>
   <div class="paper-body">
    ${previewRows[mode].map(([zh,en,a,b],i)=>`
      ${zh?`<b>${t(zh,en)}</b>`:""}
      <div class="preview-row">${(mode==="minutes"&&i>0)||(mode==="tasks"&&i<2)?'<i class="tickbox"></i>':""}<span>${t(a,b)}</span></div>`).join("")}
   </div>
  </div>`;
}

function landing(){
  const english=state.lang==="en", plans=state.config.plans;
  document.documentElement.lang=english?"en":"zh-CN";
  document.title=t("叠笺 Foldnote · 会议整理助手","Foldnote · Meeting notes made useful");
  const open=state.config.registration;
  const paidDemo=state.config.sandbox;
  const cta=state.user?"workspace":open?"register":"login";
  const faq=[
    [t("原始会议记录会被保存吗？","Do you save my raw notes?"),
     t("叠笺不单独保存原文。历史记录会保留首行前 40 字作为标题和整理结果，其中可能包含原文内容，可以在工作台删除。","Foldnote stores the first 40 characters of your first line as a title, plus the output. These may include excerpts. Delete a saved record from your history at any time.")],
    [t("整理时会调用外部 AI 吗？","Are notes sent to an AI provider?"),
     state.config.engine==="local" ? t("当前站点使用服务器上的关键词规则，不向外部模型传输内容。建议用简明短句，标注负责人和时间。","This site uses local rules on its server. Nothing is sent to an external model. Use short sentences with clear owners and dates.") :
     t("此站点已启用远程模型，提交的内容会发送给部署者配置的服务。请先移除敏感信息。","This site uses a remote model. Remove sensitive details before submitting your notes.")],
    [t("怎样扣除额度？","How do credits work?"),
     t("每次成功整理消耗 1 次，失败自动退回。每 30 天刷新免费额度，未用完的当期额度不结转。","Each successful request uses one credit. Failed requests are refunded. Free credits refresh every 30 days and do not roll over.")],
    [t("会真的扣款吗？","Will I be charged?"),
     t("本站没有连接支付机构，不收集银行卡或支付凭证，也不会自动续费。","This site never requests card details, collects payment or renews automatically.")]
  ];
  app.innerHTML=`<div class="site ${english?"english":""}">
    <header class="public-nav wrap">${logo}
      <nav><a href="#how">${t("工作流程","How it works")}</a><a href="#plans">${t("套餐","Pricing")}</a><a href="#faq">${t("常见问题","FAQ")}</a></nav>
      <div class="flex"><button class="plain lang" data-act="language">${icon("globe")} ${t("EN","中文")}</button>
      ${state.user||!open?"":`<button class="plain" data-act="login">${t("登录","Sign in")}</button>`}
      <button class="primary" data-act="${cta}">${state.user?t("进入工作台","Workspace"):open?t("免费开始","Get started"):t("登录","Sign in")}</button></div>
    </header>
    <main>
      <section class="hero wrap">
        <div class="intro">
          <div class="eyebrow"><span class="dot"></span>${t("会议记录整理助手","MEETING NOTES ASSISTANT")}</div>
          <h1>${t("从会议碎片，","From notes")}<br><em>${t("到行动清单","to next steps")}</em>${t("。",".")}</h1>
          <p>${t("把零散的记录整理成清晰的会议纪要、行动清单和跟进邮件，让每个人都知道下一步做什么。","Turn rough meeting notes into a brief, an action list or a follow-up email so everyone knows what comes next.")}</p>
          <div class="hero-actions flex">
            <button class="primary large" data-act="${cta}">${state.user?t("进入工作台","Workspace"):open?t("免费整理第一份","Start for free"):t("登录工作台","Sign in")} ${icon("arrow")}</button>
            <a href="#how">${t("了解工作流程","See how it works")}</a>
          </div>
          <div class="fine">${icon("tick")} ${!open?t("请联系管理员开通账号","Contact your administrator for access"):t(`每 30 天免费 ${plans.free.quota} 次 · 无需绑定银行卡`,`${plans.free.quota} free credits every 30 days · No card needed`)}</div>
        </div>
        <div class="art">
          <span class="burst">✦</span><span class="burst small">✦</span>
          <div class="paper-stack"><div id="preview">${preview()}</div></div>
          <span class="paperclip" aria-hidden="true"></span>
          <span class="result-tag">${icon("tick")} ${t("整理完成","Ready to share")}</span>
          <div class="example-caption">${t("点击上方标签，切换整理示例","Switch tabs to preview each format")}</div>
        </div>
      </section>
      <section class="how wrap" id="how">
        <h2>${t("三步，收好一场会","Three steps to wrap up")}</h2>
        <div class="features">
        ${[
          ["note",t("贴入会议记录","Paste your notes"),t("从文档或聊天复制原文，保留日期、名字和决定。","Copy key names, dates and decisions from a document or chat.")],
          ["sparkle",t("选择整理方式","Choose a format"),t("回顾会议、分派任务或准备邮件，按需切换格式。","Choose a recap, action list or follow-up email.")],
          ["copy",t("复制或导出","Copy or download"),t("核对结果后复制到群聊，或下载文本文件留存。","Review the output, paste it into chat or download a text file.")]
        ].map(([key,title,desc],i)=>`<article><div class="step">${icon(key)} <span>0${i+1}</span></div><h3>${title}</h3><p>${desc}</p></article>`).join("")}
        </div>
      </section>
      <section class="plans wrap" id="plans">
        <h2>${t("选择合适的额度","Choose your allowance")}</h2>
        <p>${paidDemo?t("演示套餐 · 无真实扣款 · 无自动续费","Demo plans · No real payments · No auto-renewal"):t("可使用管理员发放的兑换码开通 · 无自动续费","Use a voucher to upgrade · No auto-renewal")}</p>
        <div class="plan-grid">${["free","pro"].map((plan,i)=>`<article class="plan ${i?"pro":""}">
          <h3>${t(names[plan],i?"Pro":"Free")}</h3>
          <div class="amount">${!paidDemo&&i?t("兑换码","Voucher"):price(plans[plan].price)} <small>/ ${t("30 天","30 days")}</small></div>
          <p>${t(`${plans[plan].quota} 次整理 · 包含全部三种格式和历史记录`,`${plans[plan].quota} credits · All formats and history`)}</p>
          <button class="${i?"primary":"outline"}" data-act="${state.user&&i?"billing":cta}">${i?paidDemo?t("查看演示套餐","Explore demo"):t("使用兑换码","Redeem voucher"):open?t("进入免费版","Start free"):t("登录","Sign in")} ${icon("arrow")}</button>
        </article>`).join("")}</div>
      </section>
      <section class="faq wrap" id="faq"><h2>${t("常见问题","Questions")}</h2>
        ${faq.map(([question,answer])=>`<details><summary>${question}</summary><p>${answer}</p></details>`).join("")}
      </section>
    </main>
    <footer class="wrap">${logo}<button class="plain toggle-theme" data-act="theme">${document.body.dataset.theme==="night"?t("切换纸笺风格","Paper theme"):t("切换夜蓝风格","Night theme")}</button><span>${paidDemo?t("演示应用 · 不提供真实支付","Demo app · No real payments"):t("兑换码授权 · 不提供在线支付","Voucher access · No online payments")}</span></footer>
  </div>`;
}

modal.addEventListener("close",()=>{
  if(modal.open)return;
  modal.replaceChildren();
  entitlements.discardSecrets();
});
window.addEventListener("pagehide",()=>{
  if(modal.open)modal.close();
  modal.replaceChildren();
  entitlements.discardSecrets();
  const input=document.querySelector("#redeem-preview input");
  if(input)input.value="";
});
function dialog(title,content) {
  modal.className="";
  modal.innerHTML=`<div class="dialog-top"><h2 id="dialogTitle">${title}</h2><button class="plain" data-act="close" aria-label="${t("关闭","Close")}">${icon("close")}</button></div>${content}`;
  if(!modal.open) modal.showModal();
  const field=modal.querySelector("input");
  if(field) field.focus();
}
function authForm(action){
  const signup=action==="register"&&state.config.registration;
  dialog(signup?t("开启你的工作台","Create an account"):t("欢迎回来","Welcome back"),`
    <p>${signup?t("每 30 天提供免费额度，注册后直接使用。","Free credits every 30 days. The workspace is in Chinese."):t("登录叠笺，继续整理会议记录。","Sign in to your Chinese-language workspace.")}</p>
    <form id="auth" data-action="${action}">
      <label>${t("邮箱","Email")}<input type="email" required maxlength="254" name="email" autocomplete="email" placeholder="name@example.com"></label>
      <label>${t("密码","Password")}<input type="password" required minlength="10" maxlength="128" name="password" autocomplete="${signup?"new-password":"current-password"}" placeholder="${t("10 – 128 个字符","10 – 128 characters")}"></label>
      <div class="form-error" role="alert"></div>
      <button class="primary">${signup?t("注册并开始","Create account"):t("登录","Sign in")} ${icon("arrow")}</button>
    </form>
    <button ${state.config.registration?"":"hidden"} class="plain switch" data-act="${signup?"login":"register"}">${signup?t("已有账号？直接登录","Already registered? Sign in"):t("没有账号？免费注册","New here? Register for free")}</button>`);
}

function workspace(page="write"){
  if(!state.user) return authForm("login");
  state.page=page;
  document.documentElement.lang="zh-CN";
  document.title="叠笺 · 工作台";
  const user=state.user;
  const tabs=[["write","整理会议","note"],["history","历史记录","history"],["billing","套餐与订单","wallet"]];
  if(user.role==="admin") tabs.push(["admin","管理后台","admin"]);
  app.innerHTML=`<div class="desk">
    <header>${logo}<div class="user"><span>${esc(user.email)}</span>
      <button class="plain account-button ${page==="security"?"current":""}" data-act="security" title="账号安全" aria-label="账号安全">${icon("lock")}<span>账号安全</span></button><button class="plain" data-act="logout" title="退出登录" aria-label="退出登录">${icon("exit")}</button></div></header>
    <div class="work-grid">
      <aside>
        <nav>${tabs.map(([key,title,pic])=>`<button class="plain ${key===page||(key==="admin"&&page==="batches")?"current":""}" data-act="${key}">${icon(pic)}${title}</button>`).join("")}</nav>
        <div class="balance" id="balance">${balance()}</div>
      </aside>
      <main id="work"><p class="loading">加载中…</p></main>
    </div>
  </div>`;
  const target=$("#work");
  Promise.resolve().then(async()=>{
    if(page==="write") target.innerHTML=editor();
    if(page==="history"){
      const data=await api("history");
      if(target!==$("#work"))return;
      state.history=data.items;
      state.user=data.user;
      $("#balance").innerHTML=balance();
      target.innerHTML=historyPage();
    }
    if(page==="billing"){
      const [orders,profile,records]=await Promise.all([api("billing/orders"),api("me"),api("billing/redemptions")]);
      if(target!==$("#work"))return;
      if(!profile.user) return clearSession();
      state.user=profile.user;
      $("#balance").innerHTML=balance();
      target.innerHTML=billingPage(orders,records);
    }
    if(page==="security"){
      const data=await api("account/security");
      if(target===$("#work"))target.innerHTML=entitlements.securityPage(data);
    }
    if(page==="batches"){
      await entitlements.adminBatches(target);
    }
    if(page==="admin"){
      const data=await api(`admin/summary?page=${state.adminPage}&search=${encodeURIComponent(state.search)}`);
      target.innerHTML=adminPage(data);
    }
  }).catch(error=>{target.innerHTML=`<p class="panel">${esc(error.message)}</p>`;});
  window.scrollTo(0,0);
}
function balance(){
  const u=state.user;
  return `<div class="between"><b>${names[u.plan]}</b><span>剩余 ${u.balance} 次</span></div>
    <progress value="${u.remaining}" max="${u.quota}" aria-label="剩余额度"></progress>
    <small>本期 ${u.remaining}/${u.quota}${u.bonus?` · 赠送 ${u.bonus}`:""}<br>${when(u.period_end).split(" ")[0]} ${u.plan==="free"?"刷新":"到期"}</small>`;
}
function title(text,sub){
  return `<div class="work-title"><h1>${text}</h1><p>${sub}</p></div>`;
}
function empty(message){
  return `<div class="empty">${icon("note")}<p>${message}</p></div>`;
}
function resultHTML(job){
  if(!job)return empty("整理后的内容将显示在这里");
  return `<div class="between"><span class="strong">${modes[job.mode][0]}</span>
    <div class="actions">
      <button class="plain" data-act="copy">${icon("copy")}复制</button>
      <button class="plain" data-act="download">${icon("download")}导出</button>
    </div>
  </div><pre id="output">${esc(job.result)}</pre><small>${when(job.created)} · ${job.engine==="local"?"本地规则":"远程 AI"} · 请核对内容后再分享</small>`;
}
function editor(){
  const local=state.config.engine==="local";
  return `${title("整理会议",local?"当前使用本地关键词规则，不调用外部模型。分行记录负责人和日期，效果更好。":"当前使用远程 AI。提交的原文会发送给外部模型，请先移除敏感信息。")}
    <div class="editor-grid">
      <section class="panel">
        <div class="between"><label for="notes" class="strong">会议原文</label><button class="plain" data-act="sample">填入示例</button></div>
        <textarea id="notes" maxlength="6000" placeholder="把零散记录粘贴到这里…&#10;&#10;例如：&#10;周一例会确定了新品方案。&#10;小林负责周三提交商品图。">${esc(state.text)}</textarea>
        <div class="between"><small>${local?"仅在本站处理":"会发送给外部模型"}</small><small id="count">${state.text.length} / 6000</small></div>
        <div class="choices">${Object.entries(modes).map(([k,v])=>`<button class="plain ${state.mode===k?"current":""}" data-act="mode" data-key="${k}" aria-pressed="${state.mode===k}">${v[0]}</button>`).join("")}</div>
        <button class="primary full" data-act="generate" ${state.busy?"disabled":""}>${icon("sparkle")}${state.busy?"整理中…":"开始整理 · 1 次"}</button>
        <small class="note">历史记录会保存首行前 40 字和整理结果。</small>
      </section>
      <section class="panel result">${resultHTML(state.job)}</section>
    </div>`;
}
function historyPage(){
  return `${title("历史记录","最近 50 份整理结果。删除后无法恢复。")}
  <section class="panel">${state.history.length?state.history.map((item,i)=>`
    <div class="history-row">
      <button class="plain history-item" data-act="open-job" data-key="${i}">${icon(modes[item.mode][2])}<span>${esc(item.title)}<small>${modes[item.mode][0]} · ${when(item.created)}</small></span></button>
      <button class="plain danger" data-act="delete-job" data-key="${i}" aria-label="删除记录">${icon("bin")}</button>
    </div>`).join(""):empty("还没有记录。试试在“整理会议”中填入示例。")}</section>`;
}
function billingPage(orders,records){
  const u=state.user;
  const p=state.config.plans.pro;
  const status={paid:"模拟成功",cancelled:"已取消",pending:"待确认",expired:"已失效"};
  return `${title("套餐与订单",state.config.sandbox?"可使用兑换码开通权益，也可体验沙盒订单。无真实付款或自动续费。":"填写管理员发放的兑换码开通权益，本站不提供在线支付。")}
  <div class="editor-grid">
    <section class="panel"><h3>当前套餐 · ${names[u.plan]}</h3>
      <div class="amount">${u.balance} <small>次可用</small></div>
      <p>本期剩余 ${u.remaining} / ${u.quota} 次，另赠 ${u.bonus} 次。</p>
      <small>${when(u.period_end)} ${u.plan==="free"?"刷新免费额度":"回到免费版"}</small>
    </section>
    <section class="panel pro"><h3>专业版 · ${state.config.sandbox?"沙盒":"兑换码"}</h3>
      <div class="amount">${state.config.sandbox?price(p.price):p.quota+" 次"} <small>/ 30 天</small></div>
      <p>每期 ${p.quota} 次，到期自动恢复免费版。</p>
      ${state.config.sandbox?`<button class="primary" data-act="checkout" ${u.plan==="pro"?"disabled":""}>${u.plan==="pro"?"已开通":"模拟开通专业版"}</button>`:""}
    </section>
  </div>
  ${entitlements.redeemPanel(records)}
  <section class="panel orders order-list"><h3>最近订单</h3>${orders.length?orders.map(order=>`
    <div class="history-row">
      <div>专业版 · ${price(order.amount)} · ${status[order.status]}<small>${when(order.created)} · ${order.id}</small></div>
      ${order.status==="pending"?`<div class="actions"><button class="plain danger" data-act="cancel-order" data-key="${order.id}">取消</button>${state.config.sandbox?'<button class="plain" data-act="checkout">继续</button>':""}</div>`:""}
    </div>`).join(""):`<p>暂无订单</p>`}</section>`;
}
function adminPage(data){
  const c=data.counts;
  const max=Math.max(...data.daily.map(d=>d.jobs),1);
  const labels={grant:"赠送",disable:"停用",enable:"启用","role:admin":"设为管理员","role:user":"设为用户",
    "voucher:issue":"签发","voucher:revoke":"撤销兑换码","create-user":"创建用户","create-admin":"创建管理员","password":"本地重设密码"};
  return `${title("管理后台","统计包含已删除记录的成功次数。金额仅代表沙盒订单。")}
    <div class="stats">${[["用户数",c.accounts],["专业版用户",c.pro],["累计整理",c.jobs],["模拟成交",price(c.cents)]].map(([label,val])=>`<div class="panel"><small>${label}</small><b>${val}</b></div>`).join("")}</div>
    <section class="panel voucher-banner between">
      <div class="voucher-intro"><span class="gift-icon">${icon("gift")}</span>
        <div><h3>兑换码管理</h3><small>批量签发额度或专业版，追踪兑换和撤销记录。</small></div>
      </div>
      <button class="primary" data-act="batches">管理兑换码 ${icon("arrow")}</button>
    </section>
    <section class="panel"><h3>近 7 日整理次数 <small>UTC</small></h3>
    <div class="chart">${data.daily.map(d=>`<div><small>${new Date(d.date*1000).toISOString().slice(5,10)}</small><progress value="${d.jobs}" max="${max}" aria-label="整理次数"></progress><span>${d.jobs}</span></div>`).join("")}</div></section>
    <section class="panel orders">
      <form class="between search" id="search"><h3>用户管理 · ${data.total}</h3><div class="flex"><input type="search" name="search" aria-label="邮箱搜索" placeholder="搜索邮箱" value="${esc(state.search)}"><button class="outline">搜索</button></div></form>
      ${data.items.map(u=>`<div class="history-row">
        <div>${esc(u.email)}<small>#${u.id} · ${names[u.plan]} · 余 ${u.balance} 次 · ${u.role==="admin"?"管理员":u.disabled?"已停用":"正常"}</small></div>
        ${u.role==="admin"?"":`<div class="actions"><button class="plain" data-act="grant" data-key="${u.id}">赠送</button><button class="plain danger" data-act="${u.disabled?"enable":"disable"}" data-key="${u.id}">${u.disabled?"启用":"停用"}</button></div>`}
      </div>`).join("")||"<p>未找到用户</p>"}
      <div class="between"><button class="plain" data-act="prev-page" ${state.adminPage===1?"disabled":""}>上一页</button>第 ${state.adminPage} 页<button class="plain" data-act="next-page" ${state.adminPage*20>=data.total?"disabled":""}>下一页</button></div>
    </section>
    <section class="panel orders"><h3>最近管理操作</h3>
      ${data.audit.map(a=>`<p>${esc(a.actor||"命令行")}${a.actor===a.target?"":` → ${esc(a.target)}`} · ${labels[a.action]||"账号操作"} ${a.value?`${a.value} ${a.action.startsWith("voucher:")?"张":"次"}`:""}<small>${when(a.created)}</small></p>`).join("")}
    </section>`;
}

async function generate(){
  if(state.busy)return;
  if(state.text.trim().length<6)return toast("请先输入至少 6 个字符");
  state.busy=true;
  const email=state.user.email;
  $("#work").innerHTML=editor();
  try{
    const request_id=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,"0")).join("");
    const data=await api("generate",{mode:state.mode,text:state.text,request_id});
    if(state.user?.email!==email)return;
    state.user=data.user;
    state.job=data.job;
    if($("#balance"))$("#balance").innerHTML=balance();
    toast("整理完成，已存入历史记录");
  } finally{
    state.busy=false;
    if(state.page==="write"&&$("#work"))$("#work").innerHTML=editor();
  }
}
async function checkout(){
  const order=await api("billing/orders",{});
  workspace("billing");
  dialog("模拟支付",`<p>专业版 · 30 天 · ${price(order.amount)}</p><small>订单 ${order.id}</small><p>确认后立即重置为 ${state.config.plans.pro.quota} 次，未使用的免费额度不结转，赠送额度保留。订单 15 分钟内有效。</p><p><b>仅限沙盒，不会扣款。</b></p>
    <div class="between"><button class="outline" data-act="cancel-order" data-key="${order.id}">取消订单</button><button class="primary" data-act="pay" data-key="${order.id}">确认模拟支付</button></div>`);
}

async function handle(button){
  const {act,key}=button.dataset;
  switch(act){
    case "home": landing();window.scrollTo(0,0);break;
    case "language":{
      const url=new URL(location.href);
      if(state.lang==="en")url.searchParams.delete("lang");
      else url.searchParams.set("lang","en");
      location.assign(url);break;
    }
    case "theme":{
      const url=new URL(location.href);
      url.searchParams.set("theme",document.body.dataset.theme==="night"?"paper":"night");
      location.assign(url);break;
    }
    case "preview":state.preview=key;$("#preview").innerHTML=preview();break;
    case "login":case "register":authForm(act);break;
    case "close":modal.close();break;
    case "logout": await api("logout",{});clearSession();break;
    case "workspace":workspace();break;
    case "write":case "history":case "billing":case "admin":workspace(act);break;
    case "sample":state.text=sample;$("#notes").value=sample;$("#count").textContent=sample.length+" / 6000";break;
    case "mode":state.mode=key;$("#work").innerHTML=editor();break;
    case "generate":await generate();break;
    case "copy":{
      const text=$("#output").textContent;
      if(navigator.clipboard){
        await navigator.clipboard.writeText(text);toast("已复制到剪贴板");
      }else{
        const range=document.createRange();range.selectNodeContents($("#output"));
        const selection=getSelection();selection.removeAllRanges();selection.addRange(range);toast("已选中结果，请手动复制");
      }break;
    }
    case "download":{
      const link=document.createElement("a");
      link.href=URL.createObjectURL(new Blob([$("#output").textContent],{type:"text/plain;charset=utf-8"}));
      link.download="Foldnote-"+Date.now()+".txt";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);break;
    }
    case "open-job":dialog("整理记录",resultHTML(state.history[key]));break;
    case "delete-job":dialog("删除记录？",`<p>将永久删除标题与结果，已用额度不会恢复。</p><button class="primary full" data-act="delete-confirm" data-key="${key}">确认删除</button>`);break;
    case "delete-confirm":{
      const id=state.history[key].id;
      await api("history/"+id+"/delete",{});
      if(state.job?.id===id)state.job=null;
      modal.close();workspace("history");break;
    }
    case "checkout":await checkout();break;
    case "pay":case "cancel-order":{
      const result=await api("billing/orders/"+key+"/"+(act==="pay"?"confirm":"cancel"),{});
      if(act==="pay")state.user=result;
      modal.close();workspace("billing");toast(act==="pay"?"模拟支付成功，未产生费用":"已取消订单");break;
    }
    case "grant":case "enable":case "disable":{
      const email=button.closest(".history-row").firstElementChild.firstChild.textContent;
      const action={grant:"赠送额度",enable:"启用账号",disable:"停用账号"}[act];
      dialog(action,`<p>${esc(email)}</p><form id="admin-action" data-key="${key}" data-action="${act}">
        ${act==="grant"?'<label>赠送次数<input required type="number" name="amount" min="1" max="1000" value="10"></label>':""}
        <div class="form-error" role="alert"></div><button class="primary">确认${action}</button></form>`);break;
    }
    case "next-page":state.adminPage++;workspace("admin");break;
    case "prev-page":state.adminPage--;workspace("admin");break;
    default:await entitlements.click(button);
  }
}

document.addEventListener("click",async event=>{
  const button=event.target.closest("button[data-act]");
  if(!button||button.disabled)return;
  button.disabled=true;
  try{await handle(button);}catch(error){
    if(modal.open) {
      let warning=modal.querySelector(".form-error");
      if(!warning){warning=document.createElement("p");warning.className="form-error";modal.append(warning);}
      warning.textContent=error.message;
    }else toast(error.message);
  }finally{button.disabled=false;}
});
document.addEventListener("input",event=>{
  if(event.target.id==="notes"){
    state.text=event.target.value;
    $("#count").textContent=state.text.length+" / 6000";
  }
});
document.addEventListener("submit",async event=>{
  event.preventDefault();
  const form=event.target;
  const fields=Object.fromEntries(new FormData(form));
  const button=form.querySelector("button");
  if(button.disabled)return;
  button.disabled=true;
  try{
    if(form.id==="auth"){
      const result=await api(form.dataset.action,fields);
      state.user=result.user;
      state.csrf=result.csrf;
      modal.close();modal.innerHTML="";workspace();
    }else if(form.id==="search"){
      state.search=fields.search;state.adminPage=1;workspace("admin");
    }else if(form.id==="admin-action"){
      await api("admin/users/"+form.dataset.key,{action:form.dataset.action,amount:Number(fields.amount||0)});
      modal.close();workspace("admin");toast("操作已记录");
    }else await entitlements.submit(form, fields);
  }catch(error){
    const output=form.querySelector(".form-error");
    if(output)output.textContent=error.message;else toast(error.message);
  }finally{button.disabled=false;}
});

async function boot(){
  state.config=await api("config");
  const session=await api("me").catch(()=>({}));
  if(session.user){state.user=session.user;state.csrf=session.csrf;workspace();}
  else landing();
}
boot().catch(()=>app.innerHTML='<p class="loading">无法连接服务，请稍后刷新。</p>');

