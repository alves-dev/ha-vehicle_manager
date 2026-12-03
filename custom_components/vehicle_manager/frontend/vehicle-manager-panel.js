const escapeHTML = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

class VehicleManagerPanel extends HTMLElement {
  constructor() {
    super();
    this.tab = "vehicles";
    this.vehicles = [];
    this.mileageReadings = [];
    this.selectedMileageVehicleId = null;
    this.maintenance = [];
    this.maintenanceHistory = [];
    this.tags = [];
    this.expenses = {items: [], pages: 1};
    this.year = new Date().getFullYear();
    this.years = [this.year];
    this.tagFilter = "";
    this.page = 1;
    this.editingVehicleId = null;
    this.editingMaintenanceId = null;
    this.editingExpenseId = null;
    this.error = "";
    this.message = "";
    this.attachShadow({mode:"open"});
    this._hass = null;
    this._loaded = false;
  }

  set hass(value) {
    this._hass = value;
    this.toggleAttribute("dark", Boolean(value?.themes?.darkMode));
    if (value && !this._loaded) {
      this._loaded = true;
      this.load();
    }
  }

  get hass() { return this._hass; }

  connectedCallback() {
    if (this._hass && !this._loaded) {
      this._loaded = true;
      this.load();
    }
  }

  async api(resource, body = null, query = "") {
    const accessToken = this.hass?.auth?.data?.access_token;
    if (!accessToken) {
      throw new Error("The Home Assistant session is not available yet.");
    }
    const path = `/api/vehicle_manager/${resource}${query}`;
    const response = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: {
        Authorization: `Bearer ${accessToken}`,
        ...(body ? {"Content-Type":"application/json"} : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
    });
    const text = await response.text();
    let data;
    try { data = text ? JSON.parse(text) : {}; }
    catch { throw new Error(`Invalid API response (${response.status}).`); }
    if (!response.ok) throw new Error(data.message || `API request failed (${response.status}).`);
    return data;
  }

  async load() {
    try {
      [this.vehicles, this.maintenance, this.tags, this.maintenanceHistory] = await Promise.all(
        ["vehicles","maintenance","tags","maintenance_history"].map(async (resource) => (await this.api(resource)).items),
      );
      if (!this.vehicles.some((vehicle) => vehicle.id === this.selectedMileageVehicleId)) {
        this.selectedMileageVehicleId = this.vehicles[0]?.id ?? null;
      }
      this.mileageReadings = this.selectedMileageVehicleId
        ? (await this.api("mileage", null, `?vehicle_id=${this.selectedMileageVehicleId}`)).items
        : [];
      this.years = [...new Set([...(this.year ? [Number(this.year)] : []), ...(await this.api("years")).items])].sort((a,b)=>b-a);
      const filters = new URLSearchParams({page:this.page});
      if (this.year) filters.set("year",this.year);
      if (this.tagFilter) filters.set("tag_id",this.tagFilter);
      this.expenses = await this.api("expenses", null, `?${filters}`);
      this.error = "";
    } catch (error) { this.error = error.message; }
    this.render();
  }

  async save(resource, data) {
    this.message = "";
    try {
      await this.api(resource, data);
      this.message = "Saved successfully.";
      this.error = "";
      if (resource === "vehicles" && data.id && !data.operation) this.editingVehicleId = null;
      if (resource === "maintenance" && data.id && !data.operation) this.editingMaintenanceId = null;
      if (resource === "expenses" && data.id && !data.operation) this.editingExpenseId = null;
      await this.load();
      return true;
    } catch (error) { this.message = ""; this.error = error.message; this.render(); return false; }
  }

  form(resource, content) {
    return `<form data-resource="${resource}">${content}<button>Save</button></form>`;
  }

  vehicleForm() {
    return `<article><h3>Add vehicle</h3>${this.form("vehicles", `
      <label>Make<input name="brand" required></label><label>Model<input name="model" required></label>
      <label>License plate<input name="plate" required></label><label>Year<input name="year" type="number" required></label>
      <label>FIPE code<input name="fipe_code"></label>
      <label>City fuel economy (km/L)<input name="city_efficiency_km_l" type="number" min="0.01" step="0.01"></label>
      <label>Highway fuel economy (km/L)<input name="highway_efficiency_km_l" type="number" min="0.01" step="0.01"></label>`)}</article>`;
  }

  vehicleEditForm(vehicle) {
    return `<h3>Edit vehicle</h3><form data-resource="vehicles" data-vehicle-edit="${vehicle.id}">
      <label>Make<input name="brand" value="${escapeHTML(vehicle.brand)}" required></label>
      <label>Model<input name="model" value="${escapeHTML(vehicle.model)}" required></label>
      <label>License plate<input name="plate" value="${escapeHTML(vehicle.plate)}" required></label>
      <label>Year<input name="year" type="number" value="${vehicle.year}" required></label>
      <label>FIPE code<input name="fipe_code" value="${escapeHTML(vehicle.fipe_code || "")}"></label>
      <label>City fuel economy (km/L)<input name="city_efficiency_km_l" type="number" min="0.01" step="0.01" value="${vehicle.city_efficiency_km_l ?? ""}"></label>
      <label>Highway fuel economy (km/L)<input name="highway_efficiency_km_l" type="number" min="0.01" step="0.01" value="${vehicle.highway_efficiency_km_l ?? ""}"></label>
      <button>Save changes</button><button type="button" class="secondary" data-action="cancel-edit">Cancel</button></form>`;
  }

  vehiclesView() {
    return `${this.vehicleForm()}<div class="grid">${this.vehicles.map((v) => `<article>
      ${this.editingVehicleId === v.id ? this.vehicleEditForm(v) : `
      <h3>${escapeHTML(v.brand)} ${escapeHTML(v.model)}</h3><p>License plate: ${escapeHTML(v.plate)}</p>
      <p>Year: ${v.year}${v.current_mileage != null ? ` · ${v.current_mileage} km` : ""}</p>
      <p>City: ${v.city_efficiency_km_l == null ? "—" : `${v.city_efficiency_km_l} km/L`} · Highway: ${v.highway_efficiency_km_l == null ? "—" : `${v.highway_efficiency_km_l} km/L`}</p>
      <div class="actions"><button class="secondary" data-action="edit-vehicle" data-id="${v.id}">Edit</button>
      <button class="danger" data-action="delete-vehicle" data-id="${v.id}">Delete</button></div>`}</article>`).join("")}</div>`;
  }

  mileageView() {
    if (!this.vehicles.length) return `<article><h3>Odometer history</h3><p>Add a vehicle to record mileage.</p></article>`;
    const options = this.vehicles.map((vehicle) => `<option value="${vehicle.id}" ${vehicle.id === this.selectedMileageVehicleId ? "selected" : ""}>${escapeHTML(vehicle.brand)} ${escapeHTML(vehicle.model)} — ${escapeHTML(vehicle.plate)}</option>`).join("");
    return `<article><h3>Odometer history</h3>
      <label>Vehicle<select id="mileage-vehicle">${options}</select></label>
      <p>Newest reading is listed first. Deleting it updates current mileage and related calculations.</p>
      <div class="table-scroll"><table><thead><tr><th>Recorded at</th><th>Mileage</th><th>Action</th></tr></thead><tbody>
      ${this.mileageReadings.length ? this.mileageReadings.map((reading, index) => `<tr>
        <td>${escapeHTML(reading.recorded_at)}</td><td>${Number(reading.mileage).toLocaleString("en-US")} km</td><td>
        ${index === 0 ? `<button class="danger" data-action="delete-latest-mileage" data-id="${this.selectedMileageVehicleId}">Delete latest</button>` : "—"}</td></tr>`).join("") : `<tr><td colspan="3">No mileage readings recorded.</td></tr>`}
      </tbody></table></div></article>`;
  }

  maintenanceView() {
    const options = this.vehicles.map((v) => `<option value="${v.id}">${escapeHTML(v.brand)} ${escapeHTML(v.model)} — ${escapeHTML(v.plate)}</option>`).join("");
    return `<article><h3>Add maintenance reminder</h3>${this.form("maintenance", `
      <label>Vehicle<select name="vehicle_id" required>${options}</select></label>
      <label>Type<input name="type" required></label><label>Interval (days)<input name="interval_days" type="number" min="1" step="1"></label>
      <label>Interval (km)<input name="interval_mileage" type="number" min="1" step="1"></label><label>Note<input name="note"></label>
      <small class="hint">Enter at least one interval. The schedule starts today and at the current odometer reading.</small>`)}</article>
      <div class="grid">${this.maintenance.map((m) => `<article>${this.editingMaintenanceId === m.id ? this.maintenanceEditForm(m) : `<h3>${escapeHTML(m.type)} · ${escapeHTML(m.brand)} ${escapeHTML(m.model)}</h3>
      <p>Progress: ${m.percentage == null ? "—" : `${Math.round(m.percentage)}%`}${m.required ? " · due" : ""}</p>
      <p>Next due: ${escapeHTML(m.next_due_at || "—")} · ${m.next_due_mileage ?? "—"} km</p>
      <div class="actions"><button class="secondary" data-action="edit-maintenance" data-id="${m.id}">Edit</button>
      <button data-action="complete-maintenance" data-id="${m.id}">Mark complete</button></div>`}</article>`).join("")}</div>
      <article><h3>Log completed maintenance</h3>${this.form("maintenance_history", `
        <label>Vehicle<select name="vehicle_id" required>${options}</select></label>
        <label>Name<input name="name" required></label>
        <label>Date<input name="completed_at" type="text" inputmode="numeric" placeholder="YYYY-MM-DD" pattern="[0-9]{4}-[0-9]{2}-[0-9]{2}" value="${new Date().toISOString().slice(0,10)}" required></label>
        <label>Description<input name="description"></label>
        <label>Mileage (km)<input name="mileage" type="number" min="0" step="1"></label>`)}</article>
      <article><h3>Maintenance history</h3>
        ${this.maintenanceHistory.length ? `<div class="table-scroll"><table><thead><tr><th>Date</th><th>Name</th><th>Vehicle</th><th>Description</th><th>Mileage</th></tr></thead><tbody>
          ${this.maintenanceHistory.map((item)=>`<tr><td>${escapeHTML(item.completed_at)}</td><td>${escapeHTML(item.name)}</td><td>${escapeHTML(item.brand)} ${escapeHTML(item.model)}</td><td>${escapeHTML(item.description||"—")}</td><td>${item.mileage==null?"—":`${Number(item.mileage).toLocaleString("en-US")} km`}</td></tr>`).join("")}
        </tbody></table></div>` : "<p>No completed maintenance recorded yet.</p>"}
      </article>`;
  }

  maintenanceEditForm(item) {
    const vehicle = this.vehicles.find((v) => v.id === item.vehicle_id);
    return `<h3>Edit maintenance</h3><form data-resource="maintenance" data-maintenance-edit="${item.id}">
      <input type="hidden" name="vehicle_id" value="${item.vehicle_id}">
      <p>Vehicle: ${vehicle ? `${escapeHTML(vehicle.brand)} ${escapeHTML(vehicle.model)} — ${escapeHTML(vehicle.plate)}` : "—"}</p>
      <label>Type<input name="type" value="${escapeHTML(item.type)}" required></label>
      <label>Interval (days)<input name="interval_days" type="number" min="1" step="1" value="${item.interval_days ?? ""}"></label>
      <label>Interval (km)<input name="interval_mileage" type="number" min="1" step="1" value="${item.interval_mileage ?? ""}"></label>
      <label>Note<input name="note" value="${escapeHTML(item.note || "")}"></label>
      <button>Save changes</button><button type="button" class="secondary" data-action="cancel-maintenance-edit">Cancel</button></form>`;
  }

  tagsView() {
    return `<article><h3>Tags</h3>${this.form("tags", `<label>Name<input name="name" required></label>`)}
      ${this.tags.map((t) => `<p>${escapeHTML(t.name)} (${t.usage_count} expenses)
      <button class="secondary" data-action="edit-tag" data-id="${t.id}">Edit</button>
      <button class="danger" data-action="delete-tag" data-id="${t.id}">Delete</button></p>`).join("")}</article>`;
  }

  expensesView() {
    const vehicleOptions=this.vehicles.map((v)=>`<option value="${v.id}">${escapeHTML(v.brand)} ${escapeHTML(v.model)} — ${escapeHTML(v.plate)}</option>`).join("");
    const tagChecks=this.tags.map((t)=>`<label class="check"><input type="checkbox" name="tag_ids" value="${t.id}">${escapeHTML(t.name)}</label>`).join("");
    return `<article><h3>Add expense</h3>${this.form("expenses", `
      <label>Vehicle<select name="vehicle_id" required>${vehicleOptions}</select></label>
      <label>Date<input name="expense_date" type="text" inputmode="numeric" placeholder="YYYY-MM-DD" pattern="[0-9]{4}-[0-9]{2}-[0-9]{2}" value="${new Date().toISOString().slice(0,10)}" required></label>
      <label>Amount (BRL)<input name="amount" type="number" min="0.01" step="0.01" required></label>
      <label>Description<input name="description" required></label>
      <label>Reference link<input name="reference_url" type="url"></label>
      <fieldset><legend>Tags</legend>${tagChecks||"<span>Add a tag in the Tags tab.</span>"}</fieldset>`)}</article>
      <article><h3>Expense history</h3><label>Year<select id="year"><option value="" ${!this.year?"selected":""}>All years</option>${this.years.map((y) => `<option value="${y}" ${Number(this.year)===y?"selected":""}>${y}</option>`).join("")}</select></label>
      <label>Tag<select id="tag-filter"><option value="">All</option><option value="untagged" ${this.tagFilter==="untagged"?"selected":""}>Untagged</option>${this.tags.map((t)=>`<option value="${t.id}" ${String(t.id)===String(this.tagFilter)?"selected":""}>${escapeHTML(t.name)}</option>`).join("")}</select></label>
      ${this.editingExpenseId ? this.expenseEditForm(this.expenses.items.find((x)=>x.id===this.editingExpenseId)) : ""}
      <div class="table-scroll"><table><thead><tr><th>Date</th><th>Vehicle</th><th>Description</th><th>Tags</th><th>Amount</th><th></th></tr></thead><tbody>
      ${this.expenses.items.map((x) => `<tr><td>${escapeHTML(x.expense_date)}</td><td>${escapeHTML(x.brand)} ${escapeHTML(x.model)}</td>
      <td>${escapeHTML(x.description)}${x.reference_url ? ` · <a href="${escapeHTML(x.reference_url)}" target="_blank" rel="noreferrer">link</a>` : ""}</td>
      <td>${x.tags.map((t) => escapeHTML(t.name)).join(", ") || "—"}</td><td>R$ ${Number(x.amount).toFixed(2)}</td><td>
      <button class="secondary" data-action="edit-expense" data-id="${x.id}">Edit</button>
      <button class="danger" data-action="delete-expense" data-id="${x.id}">Delete</button></td></tr>`).join("")}</tbody></table></div>
      <div class="actions"><button class="secondary" data-action="prev-page" ${this.page<=1?"disabled":""}>Previous</button>
      Page ${this.page}/${this.expenses.pages||1}<button class="secondary" data-action="next-page" ${this.page>=(this.expenses.pages||1)?"disabled":""}>Next</button></div></article>`;
  }

  expenseEditForm(item) {
    if (!item) return "";
    const vehicleOptions=this.vehicles.map((v)=>`<option value="${v.id}" ${v.id===item.vehicle_id?"selected":""}>${escapeHTML(v.brand)} ${escapeHTML(v.model)} — ${escapeHTML(v.plate)}</option>`).join("");
    const selectedTags=new Set(item.tags.map((t)=>t.id));
    const tagChecks=this.tags.map((t)=>`<label class="check"><input type="checkbox" name="tag_ids" value="${t.id}" ${selectedTags.has(t.id)?"checked":""}>${escapeHTML(t.name)}</label>`).join("");
    return `<form class="edit-card" data-resource="expenses" data-expense-edit="${item.id}"><h4>Edit expense</h4>
      <label>Vehicle<select name="vehicle_id" required>${vehicleOptions}</select></label>
      <label>Date<input name="expense_date" type="text" inputmode="numeric" placeholder="YYYY-MM-DD" pattern="[0-9]{4}-[0-9]{2}-[0-9]{2}" value="${escapeHTML(item.expense_date)}" required></label>
      <label>Amount (BRL)<input name="amount" type="number" min="0.01" step="0.01" value="${item.amount}" required></label>
      <label>Description<input name="description" value="${escapeHTML(item.description)}" required></label>
      <label>Reference link<input name="reference_url" type="url" value="${escapeHTML(item.reference_url||"")}"></label>
      <fieldset><legend>Tags</legend>${tagChecks||"<span>Add a tag in the Tags tab.</span>"}</fieldset>
      <div class="actions"><button>Save changes</button><button type="button" class="secondary" data-action="cancel-expense-edit">Cancel</button></div></form>`;
  }

  render() {
    const views = {vehicles:this.vehiclesView(),mileage:this.mileageView(),maintenance:this.maintenanceView(),expenses:this.expensesView(),tags:this.tagsView()};
    this.shadowRoot.innerHTML = `<style>
      :host{display:block;max-width:1280px;margin:0 auto;padding:clamp(16px,3vw,32px);color:var(--primary-text-color);--accent:var(--primary-color,#41bdf5)}
      header,.tabs,.actions{display:flex;gap:10px;align-items:center;flex-wrap:wrap}header{margin-bottom:20px;padding:18px 20px;border-radius:16px;background:linear-gradient(125deg,var(--card-background-color),var(--secondary-background-color));box-shadow:var(--ha-card-box-shadow,0 2px 8px #0002)}h1{margin:0 auto 0 0;font-size:clamp(1.5rem,3vw,2rem)}
      .brand{width:52px;height:52px;object-fit:contain}.brand.dark{display:none}:host([dark]) .brand.light{display:none}:host([dark]) .brand.dark{display:block}.version{font-size:.85rem;color:var(--secondary-text-color)}
      button{border:0;border-radius:6px;padding:9px 13px;cursor:pointer;background:var(--accent);color:white}
      button.secondary{background:var(--secondary-background-color);color:var(--primary-text-color)}button.danger{background:#b3261e}
      button:disabled{opacity:.5;cursor:default}.tabs{margin:18px 0}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}
      article{background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:14px;padding:18px;box-shadow:var(--ha-card-box-shadow,0 1px 4px #0002)}
      article h3{margin:0 0 8px}article p{margin:5px 0}.actions{margin-top:12px}form{padding:12px 0;display:flex;gap:8px;flex-wrap:wrap}fieldset{display:flex;gap:10px;flex-wrap:wrap;border:1px solid var(--divider-color);border-radius:6px}.check{display:flex;flex-direction:row;align-items:center}
      .edit-card{margin:16px 0;padding:16px;border:1px solid var(--divider-color);border-radius:12px;background:var(--secondary-background-color)}.edit-card h4{flex-basis:100%;margin:0 0 4px}
      fieldset .check{flex:0 1 auto;gap:8px;white-space:nowrap}fieldset .check input{min-width:0;margin:0}
      label{display:flex;flex-direction:column;gap:6px;font-size:.92rem}input,select{min-width:170px;padding:10px 12px;border:1px solid var(--divider-color);border-radius:8px;background:var(--card-background-color);color:var(--primary-text-color)}
      .table-scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;background:var(--card-background-color)}th,td{text-align:left;padding:10px;border-bottom:1px solid var(--divider-color)}
      .notice{padding:10px;background:var(--secondary-background-color)}.error{color:#b3261e}.hint{color:var(--secondary-text-color);flex-basis:100%}@media(max-width:600px){:host{padding:12px}table{font-size:12px}th,td{padding:6px}}
    </style><header><img class="brand light" src="/vehicle_manager/logo.png" alt="Vehicle Manager"><img class="brand dark" src="/vehicle_manager/dark_logo.png" alt="Vehicle Manager"><h1>Vehicle Manager</h1><span class="version">Integration v2026.12.3</span><button data-action="refresh">Refresh</button></header>
      <nav class="tabs">${[["vehicles","Vehicles"],["mileage","Mileage"],["maintenance","Maintenance"],["expenses","Expenses"],["tags","Tags"]].map(([id,label])=>`<button class="${this.tab===id?"":"secondary"}" data-action="tab" data-tab="${id}">${label}</button>`).join("")}</nav>
      ${this.error?`<p class="error">${escapeHTML(this.error)}</p>`:""}${this.message?`<p class="notice">${escapeHTML(this.message)}</p>`:""}${views[this.tab]}`;
    this.shadowRoot.querySelectorAll("form").forEach((form) => form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const data = Object.fromEntries(new FormData(form));
      if (form.dataset.resource === "maintenance" && !data.interval_days && !data.interval_mileage) {
        this.message = "";
        this.error = "Enter an interval in days, kilometers, or both.";
        this.shadowRoot.querySelector(".notice")?.remove();
        this.shadowRoot.querySelector("p.error:not(.validation-error)")?.remove();
        form.querySelector(".validation-error")?.remove();
        const error = document.createElement("p");
        error.className = "error validation-error";
        error.textContent = this.error;
        form.prepend(error);
        return;
      }
      if (form.dataset.vehicleEdit) data.id = Number(form.dataset.vehicleEdit);
      if (form.dataset.maintenanceEdit) data.id = Number(form.dataset.maintenanceEdit);
      if (form.dataset.resource === "expenses") {
        data.vehicle_id = Number(data.vehicle_id);
        data.tag_ids = [...form.querySelectorAll('input[name="tag_ids"]:checked')].map((input)=>Number(input.value));
        if (form.dataset.expenseEdit) data.id = Number(form.dataset.expenseEdit);
      }
      if (form.dataset.resource === "maintenance_history") data.vehicle_id = Number(data.vehicle_id);
      const saved = await this.save(form.dataset.resource, data);
      if (saved) form.reset();
    }));
    this.shadowRoot.querySelectorAll('form[data-resource="maintenance"]').forEach((form) => form.addEventListener("input", () => {
      form.querySelector(".validation-error")?.remove();
      this.shadowRoot.querySelector(".notice")?.remove();
      this.shadowRoot.querySelector("p.error:not(.validation-error)")?.remove();
      if (this.error === "Enter an interval in days, kilometers, or both.") this.error = "";
      this.message = "";
    }));
    this.shadowRoot.querySelectorAll("button[data-action]").forEach((button) => {
      button.addEventListener("click", (event) => this.handleClick(event));
    });
    this.shadowRoot.querySelector("#year")?.addEventListener("change", (event) => { this.year=event.target.value; this.page=1; this.load(); });
    this.shadowRoot.querySelector("#tag-filter")?.addEventListener("change", (event) => { this.tagFilter=event.target.value; this.page=1; this.load(); });
    this.shadowRoot.querySelector("#mileage-vehicle")?.addEventListener("change", (event) => { this.selectedMileageVehicleId=Number(event.target.value); this.load(); });
  }

  async handleClick(event) {
    const button=event.target.closest("button[data-action]");
    if (!button) return;
    const id=Number(button.dataset.id);
    const vehicle=this.vehicles.find((v)=>v.id===id);
    const maintenance=this.maintenance.find((m)=>m.id===id);
    const expense=this.expenses.items.find((x)=>x.id===id);
    switch(button.dataset.action) {
      case "tab": this.tab=button.dataset.tab; this.render(); break;
      case "refresh": await this.load(); break;
      case "prev-page": this.page--; await this.load(); break;
      case "next-page": this.page++; await this.load(); break;
      case "edit-vehicle": {
        this.editingVehicleId = this.editingVehicleId === id ? null : id;
        this.render(); break;
      }
      case "cancel-edit": this.editingVehicleId = null; this.render(); break;
      case "delete-vehicle": {
        const confirmName=prompt(`Type ${vehicle.brand} ${vehicle.model} to confirm deletion:`);
        if(confirmName!==null) await this.save("vehicles",{operation:"delete",id,confirm:confirmName}); break;
      }
      case "delete-latest-mileage":
        if (confirm("Delete the latest odometer reading? The current mileage and related calculations will be updated.")) {
          await this.save("mileage", {operation:"delete_latest", vehicle_id:id});
        }
        break;
      case "add-maintenance": {
        const type=prompt(`Maintenance type for ${vehicle.model}:`); if(!type)return;
        const interval_days=prompt("Interval (days, optional)",""); if(interval_days===null)return;
        const interval_mileage=prompt("Interval (km, optional)",""); if(interval_mileage===null)return;
        const note=prompt("Note (optional)",""); if(note===null)return;
        await this.save("maintenance",{vehicle_id:id,type,interval_days,interval_mileage,note}); break;
      }
      case "edit-maintenance": {
        this.editingMaintenanceId = this.editingMaintenanceId === id ? null : id;
        this.render(); break;
      }
      case "cancel-maintenance-edit": this.editingMaintenanceId = null; this.render(); break;
      case "complete-maintenance": await this.save("maintenance",{operation:"complete",id}); break;
      case "edit-expense": this.editingExpenseId = id; this.render(); break;
      case "cancel-expense-edit": this.editingExpenseId = null; this.render(); break;
      case "delete-expense": if(confirm("Delete this expense?")) await this.save("expenses",{operation:"delete",id}); break;
      case "edit-tag": {const name=prompt("Tag name",this.tags.find((t)=>t.id===id).name);if(name!==null)await this.save("tags",{id,name});break;}
      case "delete-tag": await this.save("tags",{operation:"delete",id}); break;
    }
  }

}

if (!customElements.get("vehicle-manager-panel")) {
  customElements.define("vehicle-manager-panel",VehicleManagerPanel);
}
