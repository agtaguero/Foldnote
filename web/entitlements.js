"use strict";
/*
 * Kept outside the main page renderer so projects with no vouchers can
 * replace the billing UI independently. Never persist codes in storage/URLs.
 */
const entitlements = (() => {
  let pendingCode = null;
  let newBatch = null;
  let activeBatch = null;
  let batchPage = 1;
  let batchSearch = "";
  let filter = "all";
  const statuses = {ready:"可用",used:"已兑换",expired:"已过期",revoked:"已撤销"};
  const display = item => item.kind==="pro" ? "专业版 · 30 天" : "赠送额度 · "+item.amount+" 次";
  const batchName = batch => esc(batch.label || "批次 "+batch.id.slice(-8));
  const codeStatus = item => `<span class="code-status ${item.status}">${statuses[item.status]}</span>`;
  const requestId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)),
    n=>n.toString(16).padStart(2,"0")).join("");

  function discardSecrets(){
    pendingCode=null;
    newBatch=null;
  }
  function reset(){
    discardSecrets();
    activeBatch=null;
    batchPage=1;
    batchSearch="";
    filter="all";
  }
  function securityPage(data){
    return `${title("账号安全","保护登录凭据，管理其他浏览器和设备的登录状态。")}
      <div class="editor-grid">
        <section class="panel account-panel">
          <h3>账号信息</h3>
          <dl>
            <dt>登录邮箱</dt><dd>${esc(state.user.email)}</dd>
            <dt>账号编号</dt><dd>#${state.user.id} · ${state.user.role==="admin"?"管理员":"普通用户"}</dd>
            <dt>注册时间</dt><dd>${when(state.user.created)}</dd>
            <dt>当前会话到期时间</dt><dd>${when(data.expires)}</dd>
            <dt>有效登录会话</dt><dd id="session-count">${data.sessions} 个</dd>
          </dl>
          <button class="outline full" data-act="revoke-others" ${data.sessions>1?"":"disabled"}>退出其他会话</button>
        </section>
        <section class="panel account-panel">
          <h3>修改密码</h3>
          <form id="change-password" class="field-stack">
            <label>当前密码<input required type="password" name="current_password" autocomplete="current-password" minlength="10" maxlength="128"></label>
            <label>新密码<input required type="password" name="new_password" placeholder="10 至 128 个字符" autocomplete="new-password" minlength="10" maxlength="128"></label>
            <label>再次输入新密码<input required type="password" name="repeat" autocomplete="new-password" minlength="10" maxlength="128"></label>
            <small>修改后，本页面会换用新会话，其他设备需重新登录。</small>
            <div class="form-error" role="alert"></div>
            <button class="primary full">${icon("lock")} 更新密码</button>
          </form>
        </section>
      </div>`;
  }

  function redeemPanel(records){
    return `<section class="panel orders redeem-panel">
      <div class="voucher-intro">
        <span class="gift-icon">${icon("gift")}</span>
        <div><h3>使用兑换码</h3><small>先核对权益，再确认兑换。无需支付。</small></div>
      </div>
      <form id="redeem-preview" autocomplete="off">
        <div class="code-field">
          <input name="code" aria-label="兑换码" type="text" maxlength="100" required autocomplete="off" autocorrect="off" spellcheck="false" placeholder="粘贴 FN- 开头的兑换码">
          <button class="primary">核对权益</button>
        </div>
        <div class="form-error" role="alert"></div>
      </form>
    </section>
    <section class="panel orders">
      <h3>兑换记录 <small>仅显示最近 50 次成功兑换</small></h3>
      ${records.length?records.map(row=>`<div class="history-row"><div>${display(row)}<small>${when(row.redeemed_at)} · ${row.mask}</small></div>${codeStatus(row)}</div>`).join(""):"<p>还没有兑换记录</p>"}
    </section>`;
  }

  function showPreview(data, code){
    if(data.replayed){
      workspace("billing");
      return toast("你已兑换过此码，未重复发放");
    }
    pendingCode=code;
    const item=data.record;
    dialog("核对兑换权益",`
      <div class="reward-summary"><b>${display(item)}</b><small>${item.mask} · ${when(item.expires)} 前有效</small></div>
      <p>兑换到 <b>${esc(data.user.email)}</b></p>
      <p>${item.kind==="pro"?`确认后立即开启 30 天专业版，额度重置为 ${state.config.plans.pro.quota} 次，赠送额度保留。未用免费额度和待确认的模拟订单将取消。`:
        `赠送额度将增加 ${item.amount} 次，现有套餐和到期时间不变。赠送次数可跨期使用。`}</p>
      <div role="alert" class="form-error"></div>
      <div class="between"><button class="outline" data-act="close">暂不兑换</button><button class="primary" data-act="redeem">确认兑换</button></div>`);
  }

  function batchSummary(data){
    const {issued,used,revoked,expired}=data.counts;
    const ready=issued-used-revoked-expired;
    const metrics=[["累计签发",issued],["尚可使用",ready],["已兑换",used],["已撤销 / 已过期",revoked+" / "+expired]];
    return `<div class="between voucher-title">
      <button class="plain" data-act="admin">← 管理后台</button>
      <button class="primary" data-act="new-batch">${icon("gift")} 批量签发</button>
    </div>
    ${title("兑换码管理","每张码只能兑换一次。完整兑换码仅在签发时显示，历史报表仅含脱敏数据。")}
    <div class="stats">${metrics.map(([label,value])=>`<div class="panel"><small>${label}</small><b>${value}</b></div>`).join("")}</div>
    <section class="panel orders">
      <form class="between search" id="batch-search">
        <h3>签发批次 · ${data.total}</h3>
        <div class="flex"><input type="search" placeholder="名称或批次编号" aria-label="搜索批次" maxlength="40" name="query" value="${esc(batchSearch)}"><button class="outline">搜索</button></div>
      </form>
      ${data.items.map(batch=>`<div class="batch-row">
        <div class="batch-label"><b>${batchName(batch)}</b>
          <small>${display(batch)} · 共 ${batch.quantity} 张</small>
          <small>${when(batch.expires)} 截止</small>
        </div>
        <div class="batch-meter">
          <div class="between"><span>可用 ${batch.ready}</span><small>已兑换 ${batch.used}</small></div>
          <progress value="${batch.used}" max="${batch.quantity}" aria-label="兑换进度"></progress>
          <small>撤销 ${batch.revoked} · 过期 ${batch.expired}</small>
        </div>
        <button class="outline" data-act="view-batch" data-key="${batch.id}">查看明细 ${icon("arrow")}</button>
      </div>`).join("")||empty(batchSearch?"未找到对应批次":"点击“批量签发”，生成第一批兑换码。")}
      <div class="between pager"><button class="plain" data-act="batch-prev" ${batchPage===1?"disabled":""}>上一页</button>第 ${batchPage} 页<button class="plain" data-act="batch-next" ${batchPage*data.page_size>=data.total?"disabled":""}>下一页</button></div>
    </section>`;
  }

  function batchDetails(data){
    const batch=data.batch;
    const ready=data.items.filter(row=>row.status==="ready").length;
    const visible=data.items.filter(row=>filter==="all"||row.status===filter);
    const tabs={all:"全部",...statuses};
    return `<div class="between voucher-title">
       <button class="plain" data-act="batches">← 所有批次</button>
       <a class="outline download-link" download href="/api/admin/voucher-batches/${batch.id}/report.csv">${icon("download")} 脱敏报表 CSV</a>
      </div>
      ${title(batchName(batch),`批次编号 ${batch.id} · 签发人 #${batch.creator} · ${when(batch.created)}`)}
      <section class="panel batch-detail-top between">
        <div><h3>${display(batch)} · ${batch.quantity} 张</h3><small>兑换截止 ${when(batch.expires)} · 可用 ${ready} 张</small></div>
        <button class="outline danger" data-act="revoke-batch" data-key="${batch.id}" ${ready?"":"disabled"}>撤销全部可用码</button>
      </section>
      <section class="panel orders">
        <div class="ticket-tabs">${Object.entries(tabs).map(([key,label])=>`<button class="plain ${filter===key?"current":""}" data-act="ticket-filter" data-key="${key}">${label} ${key==="all"?data.items.length:data.items.filter(row=>row.status===key).length}</button>`).join("")}</div>
        ${visible.map(row=>`<div class="ticket-row">
          <div><b class="code-mask">${row.mask}</b><small>记录 V-${row.id}</small></div>
          <div>${codeStatus(row)}${row.redeemed_at?`<small>用户 #${row.redeemed_by} · ${when(row.redeemed_at)}</small>`:""}${row.revoked_at?`<small>管理员 #${row.revoked_by} · ${when(row.revoked_at)}</small>`:""}</div>
          ${row.status==="ready"?`<button class="plain danger" data-act="revoke-ticket" data-key="${row.id}">撤销</button>`:""}
        </div>`).join("")||"<p>暂无对应记录。</p>"}
      </section>`;
  }

  async function adminBatches(target){
    const data=await api(`admin/voucher-batches?page=${batchPage}&search=${encodeURIComponent(batchSearch)}`);
    if(target===$("#work"))target.innerHTML=batchSummary(data);
  }
  async function openBatch(id){
    const target=$("#work");
    const data=await api("admin/voucher-batches/"+id);
    if(target!==$("#work"))return;
    activeBatch=data;
    filter="all";
    target.innerHTML=batchDetails(data);
    window.scrollTo(0,0);
  }

  function issueDialog(){
    dialog("批量签发兑换码",`
      <form id="issue" class="field-stack" data-request="${requestId()}">
        <label>批次名称<input name="label" maxlength="40" placeholder="例：春季体验组" autocomplete="off"></label>
        <small>可选，限中英文、数字、空格、短横线和下划线。仅后台可见。</small>
        <label>兑换权益<select name="kind">
          <option value="credits">赠送额度 · 跨期有效</option>
          <option value="pro">专业版 · 30 天</option>
        </select></label>
        <label id="amount-field">每张赠送次数<input type="number" name="amount" min="1" max="1000" value="20" required></label>
        <div class="issue-grid">
          <label>签发数量<input type="number" name="quantity" min="1" max="100" value="5" required></label>
          <label>有效天数<input type="number" name="valid_days" min="1" max="365" value="30" required></label>
        </div>
        <small>每批限 1 至 100 张，有效期 1 至 365 天。专业版从实际兑换日开始计时。</small>
        <div role="alert" class="form-error"></div>
        <button class="primary full">生成一次性兑换码</button>
      </form>`);
    const kind=$("#issue select");
    kind.onchange=()=>{
      const credits=kind.value==="credits";
      $("#amount-field").hidden=!credits;
      $("#amount-field input").disabled=!credits;
    };
  }
  function reveal(data){
    batchPage=1;batchSearch="";
    workspace("batches");
    if(data.replayed){
      dialog("该批次已经生成",`<p>这次重复请求没有新增兑换码。如果未保存上次结果，请先撤销该批次的可用码，再重新生成。</p><button class="primary full" data-act="close">知道了</button>`);
      return;
    }
    newBatch=data;
    const b=data.batch;
    dialog("请立即保存兑换码",`<div class="reward-summary"><b>${display(b)} × ${b.quantity} 张</b>
      <small>${batchName(b)} · ${when(b.expires)} 截止</small></div>
      <p>关闭窗口后无法再次查看完整兑换码。请下载并妥善保管，持码人均可兑换。</p>
      <textarea id="one-time" aria-label="本批次完整兑换码" readonly spellcheck="false">${data.codes.map(row=>row.code).join("\n")}</textarea>
      <button class="primary full" data-act="save-codes">${icon("download")} 下载完整兑换码 CSV</button>
      <button class="plain full" data-act="close">我已保存，关闭</button>`);
    modal.classList.add("reveal-codes");
  }
  function saveCodes(){
    if(!newBatch)return;
    const {batch,codes}=newBatch;
    const rows=[["批次编号","兑换记录编号","完整兑换码","权益","数量","兑换截止(UTC)"]];
    for(const item of codes){
      rows.push(["B-"+batch.id,"V-"+item.id,item.code,batch.kind==="pro"?"专业版":"额度",batch.amount,new Date(batch.expires*1000).toISOString()]);
    }
    // Only machine-generated identifiers and fixed values go into the spreadsheet.
    const body="\ufeff"+rows.map(row=>row.join(",")).join("\r\n")+"\r\n";
    const a=document.createElement("a");
    a.href=URL.createObjectURL(new Blob([body],{type:"text/csv;charset=utf-8"}));
    a.download="foldnote-codes-"+batch.id+".csv";
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),3000);
  }

  async function click(button){
    const {act,key}=button.dataset;
    switch(act){
      case "security":case "batches":workspace(act);break;
      case "revoke-others":{
        const result=await api("account/revoke-others",{});
        workspace("security");toast(`已退出 ${result.revoked} 个其他会话`);break;
      }
      case "redeem":{
        if(!pendingCode)throw new Error("请重新输入兑换码");
        const result=await api("billing/vouchers/redeem",{code:pendingCode});
        pendingCode=null;
        state.user=result.user;
        modal.close();workspace("billing");
        toast(result.replayed?"已兑换过此码，未重复发放":display(result.record)+" 已到账");break;
      }
      case "new-batch":issueDialog();break;
      case "save-codes":saveCodes();break;
      case "view-batch":await openBatch(key);break;
      case "batch-next":batchPage++;workspace("batches");break;
      case "batch-prev":batchPage--;workspace("batches");break;
      case "ticket-filter":filter=key;$("#work").innerHTML=batchDetails(activeBatch);break;
      case "revoke-ticket":case "revoke-batch":{
        const single=act==="revoke-ticket";
        const text=single?activeBatch.items.find(row=>row.id===key).mask:batchName(activeBatch.batch)+" 中的所有可用码";
        dialog("撤销兑换码？",`<p>将撤销 <b>${text}</b>。此操作无法恢复，已到账的权益不受影响。</p>
          <div class="between"><button class="outline" data-act="close">返回</button>
          <button class="primary" data-act="confirm-revoke" data-kind="${single?"vouchers":"voucher-batches"}" data-key="${key}">确认撤销</button></div>`);
        break;
      }
      case "confirm-revoke":{
        const result=await api("admin/"+button.dataset.kind+"/"+key+"/revoke",{});
        modal.close();
        await openBatch(activeBatch.batch.id);
        toast(`撤销 ${result.revoked} 张兑换码`);break;
      }
    }
  }

  async function submit(form, fields){
    const target=$("#work");
    switch(form.id){
      case "change-password":{
        if(fields.new_password!==fields.repeat)throw new Error("两次输入的新密码不同");
        const result=await api("account/password",{current_password:fields.current_password,new_password:fields.new_password});
        state.csrf=result.csrf;state.user=result.user;
        workspace("security");toast("密码已修改，其他登录会话已失效");break;
      }
      case "redeem-preview":{
        const data=await api("billing/vouchers/preview",{code:fields.code.trim()});
        if(target!==$("#work"))return;
        form.reset();showPreview(data,fields.code.trim());break;
      }
      case "batch-search":batchSearch=fields.query;batchPage=1;workspace("batches");break;
      case "issue":{
        const result=await api("admin/voucher-batches",{
          label:fields.label.trim(),kind:fields.kind,amount:Number(fields.amount||1),
          quantity:Number(fields.quantity),valid_days:Number(fields.valid_days),request_id:form.dataset.request
        });
        if(target===$("#work")&&form===document.querySelector("#issue"))reveal(result);
        break;
      }
    }
  }
  return {securityPage,redeemPanel,adminBatches,discardSecrets,reset,click,submit};
})();
