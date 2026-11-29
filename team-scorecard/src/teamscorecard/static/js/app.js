"use strict";
document.addEventListener("alpine:init", () => {
  Alpine.data("disclosure", () => ({open:false, toggle(){this.open=!this.open;}}));
});
document.addEventListener("htmx:configRequest", event => {
  const token = document.querySelector("input[name=csrfmiddlewaretoken]");
  if(token) event.detail.headers["X-CSRFToken"] = token.value;
});
document.addEventListener("htmx:beforeSwap", event => {
  if (["day-preview", "leave-working-days"].includes(event.detail.target.id) && event.detail.xhr.status === 400) {
    event.detail.shouldSwap = true;
    event.detail.isError = false;
  }
});
document.addEventListener("DOMContentLoaded", () => {
  function setupSteppers(root) {
    for (const input of root.querySelectorAll("input[data-stepper]")) {
      if (input.closest(".stepper")) continue;
      const wrapper = document.createElement("span");
      wrapper.className = "stepper";
      input.step = input.dataset.stepper;
      const label = input.labels[0]?.textContent.replace(/:$/, "") || "value";
      const buttons = [-1, 1].map(direction => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "secondary";
        button.textContent = direction < 0 ? "-" : "+";
        button.setAttribute("aria-label", (direction < 0 ? "Decrease " : "Increase ") + label);
        button.setAttribute("aria-controls", input.id);
        button.disabled = input.disabled || Boolean(input.closest("fieldset[disabled]"));
        button.addEventListener("click", () => {
          input.stepUp(direction);
          input.dispatchEvent(new Event("input", {bubbles:true}));
          input.dispatchEvent(new Event("change", {bubbles:true}));
        });
        return button;
      });
      input.parentNode.insertBefore(wrapper, input);
      wrapper.append(buttons[0], input, buttons[1]);
    }
  }
  setupSteppers(document);
  document.addEventListener("htmx:afterSwap", event => {
    if (["planner-editor", "calendar-editor", "engineer-skill-editor"].includes(event.detail.target.id)) event.detail.target.querySelector("h2")?.focus();
  });
  const leaveForm = document.getElementById("leave-request-form");
  if (leaveForm) {
    const first = leaveForm.querySelector("[name=start_date]");
    const last = leaveForm.querySelector("[name=end_date]");
    let anchor = null;
    const paintSelection = () => {
      for (const button of leaveForm.querySelectorAll("[data-leave-date]")) {
        const selected = first.value && last.value && first.value <= button.dataset.leaveDate && button.dataset.leaveDate <= last.value;
        button.setAttribute("aria-pressed", selected ? "true" : "false");
      }
    };
    leaveForm.addEventListener("change", event => {
      if (event.target === first || event.target === last) {
        anchor = null;
        paintSelection();
      }
    });
    leaveForm.addEventListener("click", event => {
      const button = event.target.closest("[data-leave-date]");
      if (!button || button.disabled) return;
      const value = button.dataset.leaveDate;
      const completing = anchor !== null;
      const start = completing && anchor < value ? anchor : value;
      const end = completing && anchor > value ? anchor : value;
      first.value = start;
      last.value = end;
      first.dispatchEvent(new Event("change", {bubbles:true}));
      last.dispatchEvent(new Event("change", {bubbles:true}));
      anchor = completing ? null : value;
      paintSelection();
    });
    document.addEventListener("htmx:afterSwap", paintSelection);
    paintSelection();
  }
  document.getElementById("enable-push")?.addEventListener("click", async () => {
    const result = document.getElementById("push-result");
    try {
      if (!("serviceWorker" in navigator) || !("PushManager" in window)) throw new Error("Web Push is unavailable on this device.");
      const permission = await Notification.requestPermission();
      if (permission !== "granted") throw new Error("Permission was not granted; push remains disabled.");
      const encoded = JSON.parse(document.getElementById("push-key").textContent);
      const key = Uint8Array.from(atob(encoded.replaceAll("-", "+").replaceAll("_", "/") + "=".repeat((4-encoded.length%4)%4)), c => c.charCodeAt(0));
      const registration = await navigator.serviceWorker.ready;
      const subscription = await registration.pushManager.subscribe({userVisibleOnly:true, applicationServerKey:key});
      const data = subscription.toJSON();
      const response = await fetch("/my/settings/push", {method:"POST", headers:{"X-CSRFToken":document.querySelector("input[name=csrfmiddlewaretoken]").value},
        body:new URLSearchParams({endpoint:data.endpoint,p256dh:data.keys.p256dh,auth:data.keys.auth})});
      const body = await response.text();
      if (!response.ok) throw new Error(body);
      result.textContent = body;
    } catch (error) {
      result.textContent = "Could not enable push: " + error.message;
    }
  });
  const railToggle = document.getElementById("rail-toggle");
  if (railToggle) {
    const key = "tsc:compact-rail";
    let compact = false;
    try { compact = localStorage.getItem(key) === "true"; } catch { /* Preference storage may be unavailable. */ }
    const resizeRail = () => {
      railToggle.closest(".shell").classList.toggle("compact-rail", compact);
      railToggle.setAttribute("aria-pressed", String(compact));
      railToggle.title = compact ? "Expand sidebar" : "Compact sidebar";
    };
    resizeRail();
    railToggle.hidden = false;
    railToggle.addEventListener("click", () => {
      compact = !compact;
      resizeRail();
      try { localStorage.setItem(key, String(compact)); } catch { /* Keep the in-page choice. */ }
      window.dispatchEvent(new Event("resize"));
    });
  }
  for (const form of document.querySelectorAll("form[data-confirm]")) {
    form.addEventListener("submit", event => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  }
  document.getElementById("approve-all-clean")?.addEventListener("click", event => {
    for (const checkbox of event.currentTarget.form.querySelectorAll("input[name=selected]")) {
      checkbox.checked = checkbox.dataset.clean === "true";
    }
  });
  const dayForm = document.getElementById("day-form");
  if (dayForm) {
    let dirty = false;
    dayForm.addEventListener("input", () => {dirty=true;});
    dayForm.addEventListener("change", event => {
      if (event.target.name?.endsWith("-hours") && event.target.value) event.target.value = Math.round(Number(event.target.value)*4)/4;
    });
    document.getElementById("add-entry")?.addEventListener("click", () => {
      const count = document.getElementById("id_entries-TOTAL_FORMS");
      if (Number(count.value) >= 100) return;
      const template = document.getElementById("empty-entry");
      const fragment = template.content.cloneNode(true);
      for (const element of fragment.querySelectorAll("[name], [id], [for]")) {
        for (const attribute of ["name","id","for"]) {
          if(element.hasAttribute(attribute)) element.setAttribute(attribute, element.getAttribute(attribute).replaceAll("__prefix__", count.value));
        }
      }
      document.getElementById("entry-list").append(fragment);
      setupSteppers(document.getElementById("entry-list"));
      count.value = Number(count.value)+1;
      dirty=true;
    });
    dayForm.addEventListener("submit", () => {dirty=false;});
    window.addEventListener("beforeunload", event => {if(dirty){event.preventDefault();event.returnValue="";}});
  }
  const trend = document.getElementById("trend-data");
  const paretoData = document.getElementById("pareto-data");
  const paretoTarget = document.querySelector("[data-chart=pareto]");
  if (paretoData && paretoTarget && window.echarts) {
    const rows = JSON.parse(paretoData.textContent);
    const chart = echarts.init(paretoTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},legend:{data:["Hours","Cumulative %"]},
      xAxis:{type:"category",data:rows.map(row=>row.name)},yAxis:[{type:"value",name:"Hours"},{type:"value",name:"%",min:0,max:100}],
      series:[{name:"Hours",type:"bar",data:rows.map(row=>Number(row.hours))},
        {name:"Cumulative %",type:"line",yAxisIndex:1,data:rows.map(row=>row.cumulative_pct == null ? null : Number(row.cumulative_pct))}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const nonproductiveData = document.getElementById("nonproductive-data");
  const nonproductiveTarget = document.querySelector("[data-chart=nonproductive]");
  if (nonproductiveData && nonproductiveTarget && window.echarts) {
    const rows = JSON.parse(nonproductiveData.textContent);
    const chart = echarts.init(nonproductiveTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},
      xAxis:{type:"category",data:rows.map(row=>row.name)},yAxis:{type:"value",name:"%",min:0,max:100},
      series:[{name:"Non-productive share %",type:"bar",data:rows.map(row=>row.share == null ? null : Number(row.share))}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  for (const [kind, title, percent] of [["engineer-utilization", "Utilization", true], ["engineer-backlog", "Backlog", false]]) {
    const data = document.getElementById(kind+"-data");
    const target = document.querySelector("[data-chart="+kind+"]");
    if (!data || !target || !window.echarts) continue;
    const rows = JSON.parse(data.textContent);
    const css = getComputedStyle(document.documentElement);
    const chart = echarts.init(target, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"item",renderMode:"richText",formatter:params=>{
      const row=rows[params.dataIndex];
      const format=value=>value == null ? "—" : Number(value).toFixed(percent ? 1 : 0)+(percent ? "%" : "");
      return row.name+"\n"+title+": "+format(row.value)+"\nTarget: "+format(row.target)+"\nStatus: "+(row.status || "No status").replaceAll("_"," ");
    }},legend:{data:percent ? [title] : [title,"Target"]},
      xAxis:{type:"category",data:rows.map(row=>row.name)},yAxis:{type:"value",name:percent ? "%" : "Cases"},
      series:[{name:title,type:"bar",data:rows.map(row=>({value:row.value == null ? null : Number(row.value),
        itemStyle:{color:css.getPropertyValue(row.status==="on_track" ? "--good" : row.status==="watch" ? "--warn" : row.status==="needs_support" ? "--bad" : "--muted").trim()}}))},
        ...(percent ? [] : [{name:"Target",type:"line",data:rows.map(row=>row.target == null ? null : Number(row.target))}])]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const categoryWeeks = document.getElementById("category-week-data");
  const categoryWeeksTarget = document.querySelector("[data-chart=category-weeks]");
  if (categoryWeeks && categoryWeeksTarget && window.echarts) {
    const rows = JSON.parse(categoryWeeks.textContent);
    const colours = JSON.parse(document.getElementById("category-colour-data").textContent);
    const names = [...new Set(rows.flatMap(row=>Object.keys(row.category_hours)))];
    const chart = echarts.init(categoryWeeksTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},legend:{type:"scroll"},
      xAxis:{type:"category",data:rows.map(row=>row.week)},yAxis:{type:"value",name:"Hours"},
      series:names.map(name=>({name,type:"bar",stack:"hours",itemStyle:{color:colours[name]},data:rows.map(row=>Number(row.category_hours[name] || 0))}))});
    window.addEventListener("resize",()=>chart.resize());
  }
  const backlogTarget = document.querySelector("[data-chart=backlog]");
  const backlogData = document.getElementById("case-trend-data");
  if (backlogTarget && backlogData && window.echarts) {
    const rows = JSON.parse(backlogData.textContent);
    const chart = echarts.init(backlogTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},
      xAxis:{type:"category",data:rows.map(row=>row.week)},yAxis:{type:"value",name:"Backlog",minInterval:1},
      series:[{name:"Open backlog",type:"line",data:rows.map(row=>row.open_backlog == null ? null : Number(row.open_backlog))}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const certificationTiers = document.getElementById("certification-tier-data");
  const certificationTierTarget = document.querySelector("[data-chart=certification-tiers]");
  if (certificationTiers && certificationTierTarget && window.echarts) {
    const rows = JSON.parse(certificationTiers.textContent);
    const names = [...new Set(rows.flatMap(row=>Object.keys(row.counts)))];
    const chart = echarts.init(certificationTierTarget, null, {renderer:"svg"});
    const css = getComputedStyle(document.documentElement);
    chart.setOption({color:["--brand","--good","--warn","--training","--remote"].map(key=>css.getPropertyValue(key).trim()),
      tooltip:{trigger:"axis",renderMode:"richText"},legend:{type:"scroll"},
      xAxis:{type:"category",data:rows.map(row=>row.team)},yAxis:{type:"value",name:"Certifications",minInterval:1},
      series:names.map(name=>({name:name.replaceAll("_"," "),type:"bar",stack:"certifications",data:rows.map(row=>row.counts[name])}))});
    window.addEventListener("resize",()=>chart.resize());
  }
  const certificationCoverage = document.getElementById("certification-coverage-data");
  const certificationCoverageTarget = document.querySelector("[data-chart=certification-coverage]");
  if (certificationCoverage && certificationCoverageTarget && window.echarts) {
    const rows = JSON.parse(certificationCoverage.textContent);
    const chart = echarts.init(certificationCoverageTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},grid:{left:45,right:20,bottom:65,top:30},
      xAxis:{type:"category",data:rows.map(row=>row.track)},yAxis:{type:"value",name:"%",min:0,max:100},
      series:[{name:"Engineers certified %",type:"bar",data:rows.map(row=>row.percent == null ? null : Number(row.percent))}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const caseTrend = document.getElementById("case-trend-data");
  const skillCoverage = document.getElementById("skill-coverage-data");
  const skillCoverageTarget = document.querySelector("[data-chart=skill-coverage]");
  if (skillCoverage && skillCoverageTarget && window.echarts) {
    const rows = JSON.parse(skillCoverage.textContent);
    const chart = echarts.init(skillCoverageTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},legend:{data:["Proficient","Minimum"]},
      xAxis:{type:"category",data:rows.map(row=>row.name)},yAxis:{type:"value",name:"Engineers",minInterval:1},
      series:[{name:"Proficient",type:"bar",data:rows.map(row=>row.proficient)},
        {name:"Minimum",type:"line",data:rows.map(row=>row.minimum)}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const scheduleStaffing = document.getElementById("schedule-staffing-data");
  const scheduleStaffingTarget = document.querySelector("[data-chart=schedule-staffing]");
  if (scheduleStaffing && scheduleStaffingTarget && window.echarts) {
    const rows = JSON.parse(scheduleStaffing.textContent);
    const chart = echarts.init(scheduleStaffingTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},legend:{data:["Available","Minimum"]},
      xAxis:{type:"category",data:rows.map(row=>row.team+" "+row.date)},yAxis:{type:"value",name:"Engineers",minInterval:1},
      series:[{name:"Available",type:"bar",data:rows.map(row=>row.available)},
        {name:"Minimum",type:"line",data:rows.map(row=>row.working ? row.minimum : null)}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const reminderTrend = document.getElementById("reminder-trend-data");
  const reminderTarget = document.querySelector("[data-chart=reminder-completions]");
  if (reminderTrend && reminderTarget && window.echarts) {
    const rows = JSON.parse(reminderTrend.textContent);
    const chart = echarts.init(reminderTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},legend:{data:["Messages sent","Final logs"]},
      xAxis:{type:"category",data:rows.map(row=>row.week)},yAxis:{type:"value",name:"Count",minInterval:1},
      series:[{name:"Messages sent",type:"bar",data:rows.map(row=>row.messages_sent)},
        {name:"Final logs",type:"line",data:rows.map(row=>row.logs_completed)}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  for (const [kind, key, title] of [["fcr-weeks","fcr","FCR %"], ["aht-weeks","aht","Hours per resolution"]]) {
    const target = document.querySelector("[data-chart="+kind+"]");
    if (!caseTrend || !target || !window.echarts) continue;
    const rows = JSON.parse(caseTrend.textContent);
    const chart = echarts.init(target, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText",valueFormatter:value=>
      value == null ? "—" : key==="fcr" ? Number(value).toFixed(1)+"%" : Number(value).toFixed(2).replace(/0+$/, "").replace(/\.$/, "")+" h"},
      xAxis:{type:"category",data:rows.map(row=>row.week)},yAxis:{type:"value",name:title},
      series:[{name:title,type:"line",data:rows.map(row=>row[key] == null ? null : Number(row[key]))}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const netFlowTarget = document.querySelector("[data-chart=net-flow]");
  if (caseTrend && netFlowTarget && window.echarts) {
    const rows = JSON.parse(caseTrend.textContent);
    const css = getComputedStyle(document.documentElement);
    const chart = echarts.init(netFlowTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},
      xAxis:{type:"category",data:rows.map(row=>row.week)},yAxis:{type:"value",name:"New minus resolved",minInterval:1},
      series:[{name:"Net flow",type:"bar",data:rows.map(row=>({value:row.net_flow == null ? null : Number(row.net_flow),
        itemStyle:{color:css.getPropertyValue(row.net_flow_status==="on_track" ? "--good" : row.net_flow_status==="watch" ? "--warn" : "--muted").trim()}}))}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const escalationData = document.getElementById("escalation-workload-data");
  const escalationTarget = document.querySelector("[data-chart=escalation-workloads]");
  if (escalationData && escalationTarget && window.echarts) {
    const rows = JSON.parse(escalationData.textContent);
    const chart = echarts.init(escalationTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},legend:{data:["Distinct cases","Hours"]},
      xAxis:{type:"category",data:rows.map(row=>row.workload)},yAxis:[{type:"value",name:"Cases",minInterval:1},{type:"value",name:"Hours"}],
      series:[{name:"Distinct cases",type:"bar",data:rows.map(row=>row.distinct_cases)},
        {name:"Hours",type:"bar",yAxisIndex:1,data:rows.map(row=>Number(row.hours))}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const caseTarget = document.querySelector("[data-chart=cases]");
  if (caseTrend && caseTarget && window.echarts) {
    const data = JSON.parse(caseTrend.textContent);
    const hasFcr = data.some(row => row.fcr !== undefined);
    const chart = echarts.init(caseTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},legend:{data:hasFcr ? ["New","Resolved","FCR %"] : ["New","Resolved"]},
      xAxis:{type:"category",data:data.map(row=>row.week)},yAxis:hasFcr ? [{type:"value",name:"Cases"},{type:"value",name:"FCR %",min:0,max:100}] : {type:"value"},
      series:[{name:"New",type:"line",data:data.map(row=>Number(row.new_cases))},
              {name:"Resolved",type:"line",data:data.map(row=>Number(row.cases_resolved))},
              ...(hasFcr ? [{name:"FCR %",type:"line",yAxisIndex:1,data:data.map(row=>row.fcr == null ? null : Number(row.fcr))}] : [])]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const categoryData = document.getElementById("category-hours-data");
  const categoryTarget = document.querySelector("[data-chart=category-hours]");
  if (categoryData && categoryTarget && window.echarts) {
    const chart = echarts.init(categoryTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"item",renderMode:"richText"},legend:{type:"scroll",bottom:0},
      series:[{type:"pie",radius:["35%","65%"],data:Object.entries(JSON.parse(categoryData.textContent)).map(([name,value])=>({name,value:Number(value)}))}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const teamHours = document.getElementById("team-hours-data");
  const teamHoursTarget = document.querySelector("[data-chart=team-hours]");
  if (teamHours && teamHoursTarget && window.echarts) {
    const data = JSON.parse(teamHours.textContent);
    const colours = JSON.parse(document.getElementById("team-category-colours-data").textContent);
    const categories = [...new Set(data.flatMap(row=>Object.keys(row.hours)))];
    const chart = echarts.init(teamHoursTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"axis",renderMode:"richText"},legend:{type:"scroll"},
      xAxis:{type:"category",data:data.map(row=>row.name)},yAxis:{type:"value",name:"Hours"},
      series:categories.map(name=>({name,type:"bar",stack:"hours",itemStyle:{color:colours[name]},data:data.map(row=>Number(row.hours[name] || 0))}))});
    window.addEventListener("resize",()=>chart.resize());
  }
  const availability = document.getElementById("availability-data");
  const availabilityTarget = document.querySelector("[data-chart=availability]");
  if (availability && availabilityTarget && window.echarts) {
    const chart = echarts.init(availabilityTarget, null, {renderer:"svg"});
    chart.setOption({tooltip:{trigger:"item",renderMode:"richText"},legend:{type:"scroll",bottom:0},
      series:[{type:"pie",radius:["35%","65%"],data:JSON.parse(availability.textContent).map(
        row=>({name:row.name.replaceAll("_"," "),value:row.value}))}]});
    window.addEventListener("resize",()=>chart.resize());
  }
  const target = document.querySelector("[data-chart=utilization]");
  if (trend && target && window.echarts) {
    const data = JSON.parse(trend.textContent);
    const css = getComputedStyle(document.documentElement);
    const chart = echarts.init(target, null, {renderer:"svg"});
    chart.setOption({
      color:[css.getPropertyValue("--brand").trim()],
      textStyle:{color:css.getPropertyValue("--text").trim(),fontFamily:"sans-serif"},
      tooltip:{trigger:"axis",renderMode:"richText"},legend:{data:["Utilization","Target"]},grid:{left:45,right:20,bottom:40,top:35},
      xAxis:{type:"category",data:data.map(row=>row.week),axisLabel:{fontSize:10}},
      yAxis:{type:"value",name:"%"},series:[
        {name:"Utilization",type:"line",smooth:false,data:data.map(row=>row.utilization === null ? null : Number(row.utilization)),symbolSize:7,lineStyle:{width:3}},
        {name:"Target",type:"line",data:data.map(row=>row.target == null ? null : Number(row.target)),symbol:"none",lineStyle:{type:"dashed"}}
      ]
    });
    window.addEventListener("resize",()=>chart.resize());
  }
  if ("serviceWorker" in navigator && location.protocol === "https:") {
    navigator.serviceWorker.register("/sw.js").catch(() => {
      const notice = document.createElement("p");
      notice.className = "message";
      notice.textContent = "Offline static support is unavailable on this device. Your data has not been cached.";
      document.querySelector("main").append(notice);
    });
  }
});
