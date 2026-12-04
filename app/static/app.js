(() => {
  const API = "/api/v1";
  const state = {
    lang: "en",
    lat: null,
    lon: null,
    states: [],
    crops: [],
    commodities: ["rice", "wheat", "maize", "cotton", "groundnut", "chickpea", "pigeonpeas", "soybean", "mustard", "sugarcane"],
    lastRecommendedCrop: "rice",
  };

  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const inr = (n) => "₹" + Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 });

  async function apiFetch(path, opts = {}) {
    const res = await fetch(`${API}${path}`, {
      headers: { "Content-Type": "application/json" },
      ...opts,
    });
    if (!res.ok) {
      let msg = `Request failed (${res.status})`;
      try {
        const err = await res.json();
        msg = err.detail || msg;
      } catch (_) {}
      throw new Error(msg);
    }
    return res.json();
  }

  function applyLang(lang) {
    state.lang = lang;
    const dict = window.KISAN_I18N[lang] || window.KISAN_I18N.en;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const k = el.getAttribute("data-i18n");
      if (dict[k]) el.textContent = dict[k];
    });
  }

  function t(key) {
    const dict = window.KISAN_I18N[state.lang] || window.KISAN_I18N.en;
    return dict[key] || window.KISAN_I18N.en[key] || key;
  }

  function switchPage(pageId) {
    document.querySelectorAll(".page").forEach((p) => p.classList.remove("active"));
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.remove("active"));
    const pageEl = $(`page-${pageId}`);
    if (pageEl) pageEl.classList.add("active");
    const btn = document.querySelector(`.nav-btn[data-page="${pageId}"]`);
    if (btn) btn.classList.add("active");
    $("sidebar").classList.remove("open");

    if (pageId === "history") loadHistory();
    if (pageId === "mandis" && !$("mandisOutput").innerHTML.trim()) searchMandis();
    if (pageId === "shops" && !$("shopsOutput").innerHTML.trim()) searchShops();
    if (pageId === "five-year" && !$("fiveYearOutput").innerHTML.trim()) loadFiveYear();
    if (pageId === "market" && !$("marketOutput").innerHTML.trim()) loadMarketPrices();
    if (pageId === "crop-info" && !$("cropInfoOutput").innerHTML.trim()) loadCropInfo();
  }

  async function populateDistricts(stateSelectId, districtSelectId, preferredDistrict = null) {
    const st = $(stateSelectId).value;
    const distSel = $(districtSelectId);
    distSel.innerHTML = `<option value="">All Districts</option>`;
    if (!st) return;
    try {
      const data = await apiFetch(`/locations/districts?state=${encodeURIComponent(st)}`);
      (data.districts || []).forEach((d) => {
        const opt = document.createElement("option");
        opt.value = d;
        opt.textContent = d;
        distSel.appendChild(opt);
      });
      if (preferredDistrict && data.districts.includes(preferredDistrict)) {
        distSel.value = preferredDistrict;
      } else if (data.districts.length > 0) {
        distSel.value = data.districts[0];
      }
    } catch (err) {
      console.error(err);
    }
  }

  function requestGpsLocation(statusElId, onSuccess) {
    const statusEl = $(statusElId);
    if (!navigator.geolocation) {
      if (statusEl) statusEl.textContent = "This browser does not provide location access. Use a supported browser or enter your state and district manually.";
      return;
    }

    if (statusEl) statusEl.textContent = "Requesting permission to read your device location...";

    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        state.lat = Number(pos.coords.latitude.toFixed(6));
        state.lon = Number(pos.coords.longitude.toFixed(6));

        try {
          const loc = await apiFetch(
            `/locations/resolve?latitude=${state.lat}&longitude=${state.lon}`
          );
          const place = [
            loc?.town_or_village,
            loc?.district,
            loc?.state,
          ].filter(Boolean).join(", ");

          if ($("topLocLabel")) {
            $("topLocLabel").textContent = `${place || "Current location"} (GPS)`;
          }

          const usesOpenStreetMap = (loc?.resolution_method || "").includes("OpenStreetMap");
          const sourceNote = usesOpenStreetMap
            ? " Place-name data © OpenStreetMap contributors."
            : " Place name is an approximate match from local project data.";

          if (statusEl) {
            statusEl.textContent =
              `GPS coordinates: ${state.lat}, ${state.lon}` +
              (place ? ` — approximate area: ${place}.` : ".") +
              sourceNote;
          }

          if (onSuccess) onSuccess(loc);
        } catch (err) {
          if (statusEl) {
            statusEl.textContent =
              `GPS coordinates received (${state.lat}, ${state.lon}), ` +
              `but the server could not look up the area: ${err.message}`;
          }
          if (onSuccess) onSuccess(null);
        }
      },
      (err) => {
        let message = "Could not read your location.";
        if (err.code === 1) {
          message = "Location permission was denied. Allow location access for 127.0.0.1 in your browser settings, then try again.";
        } else if (err.code === 2) {
          message = "Your device could not determine a location. Turn on Windows Location services and try again.";
        } else if (err.code === 3) {
          message = "The location request timed out. Check your connection and try again.";
        }
        if (statusEl) statusEl.textContent = message;
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    );
  }

  // 1. FARMER DASHBOARD
  async function loadDashboard(saveHistory = false) {
    const out = $("dashboardOutput");
    out.innerHTML = `<div class="card">Loading your farm plan...</div>`;
    try {
      const payload = {
        state: $("dashState").value || null,
        district: $("dashDistrict").value || null,
        village_or_pin: $("dashPin").value.trim() || null,
        latitude: state.lat,
        longitude: state.lon,
        soil_type: $("dashSoilType").value,
        N: Number($("dashN").value),
        P: Number($("dashP").value),
        K: Number($("dashK").value),
        ph: Number($("dashPh").value),
        temperature: Number($("dashTemp").value),
        humidity: Number($("dashHum").value),
        rainfall: Number($("dashRain").value),
        land_area_ha: Number($("dashArea").value) || 1.0,
        save_history: saveHistory,
      };
      const d = await apiFetch("/farmer/dashboard", { method: "POST", body: JSON.stringify(payload) });
      const loc = d.selected_location;
      $("topLocLabel").textContent = `${loc.town_or_village}, ${loc.district}, ${loc.state}`;

      const rec = d.recommended_crops;
      state.lastRecommendedCrop = rec.primary_crop.toLowerCase();
      syncRecommendedCropToTabs(state.lastRecommendedCrop);

      const exp = d.estimated_cultivation_expenses;
      const prof = d.estimated_potential_profit;
      const soil = d.soil_condition_summary;
      const fert = d.fertilizer_recommendations;
      const mandi = d.nearby_mandi_summary;
      const srcInfo = d.price_data_source || {};

      const profitPositive = prof.estimated_net_profit_inr >= 0;

      out.innerHTML = `
        <div class="grid-4">
          <div class="kpi-card">
            <div class="kpi-label">📍 Selected Farm Location</div>
            <div class="kpi-value" style="font-size:1.15rem;">${esc(loc.district)}, ${esc(loc.state)}</div>
            <div class="kpi-sub">${esc(loc.town_or_village)} ${loc.pincode ? "(" + esc(loc.pincode) + ")" : ""} • Season: <strong>${esc(d.current_season)}</strong></div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">🌱 Best Suited Crop</div>
            <div class="kpi-value">${esc(rec.primary_crop)}</div>
            <div class="kpi-sub"><span class="badge badge-green">${esc(rec.match_level)} (${rec.confidence_pct}%)</span></div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">💸 Estimated Cultivation Cost</div>
            <div class="kpi-value">${inr(exp.total_expenses_inr)}</div>
            <div class="kpi-sub">For ${exp.land_area_ha} ha (${exp.land_area_acres} acres)</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">📈 Estimated Potential ${profitPositive ? "Profit" : "Loss"}</div>
            <div class="kpi-value" style="color:${profitPositive ? "var(--primary)" : "var(--danger)"}">${inr(prof.estimated_net_profit_inr)}</div>
            <div class="kpi-sub">Est. Yield: ${Number(prof.estimated_yield_kg).toLocaleString("en-IN")} kg (Not guaranteed)</div>
          </div>
        </div>

        <div class="grid-2" style="margin-top:16px;">
          <div class="card">
            <h3>🌱 Recommended Crops & Why</h3>
            <p><strong>Top Choice:</strong> ${esc(rec.display_name)}</p>
            <ul class="list-clean">
              ${rec.plain_reasons.map(r => `<li>${esc(r)}</li>`).join("")}
            </ul>
            <p><strong>Weather Stability:</strong> ${esc(rec.weather_stability)}</p>
            <div style="margin-top:10px;">
              <strong>Other Suitable Options:</strong>
              ${rec.alternatives.map(a => `<span class="badge badge-blue" style="margin-right:6px;">${esc(a.crop)} (${a.match_pct}%)</span>`).join("")}
            </div>
          </div>

          <div class="card">
            <h3>🪨 Soil Condition Summary</h3>
            <p><strong>Soil Type:</strong> ${esc(soil.soil_type)} &nbsp;|&nbsp; <strong>pH:</strong> ${soil.ph.value} (<span class="badge badge-green">${esc(soil.ph.status)}</span>)</p>
            ${soil.crop_suitability ? `<div class="notice notice-good"><strong>Suitability for ${esc(soil.crop_suitability.crop)}:</strong> ${esc(soil.crop_suitability.verdict)} (${soil.crop_suitability.score_out_of_5}/5) — ${esc(soil.crop_suitability.summary)}</div>` : ""}
            <div id="dashSoilChart" class="chart-box" style="min-height:140px;"></div>
            <p class="kpi-sub">${esc(soil.ph.advice)}</p>
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <h3>🧪 Fertilizer Plan (Organic & Chemical)</h3>
            <p><strong>Soil Gap To Add:</strong></p>
            <ul class="list-clean">
              <li><strong>Nitrogen:</strong> ${esc(fert.npk_plan.N_kg_per_ha)}</li>
              <li><strong>Phosphorus:</strong> ${esc(fert.npk_plan.P2O5_kg_per_ha)}</li>
              <li><strong>Potassium:</strong> ${esc(fert.npk_plan.K2O_kg_per_ha)}</li>
            </ul>
            <p><strong>Organic Options:</strong> ${(fert.organic_options || []).map(o => esc(o.name)).join(", ")}</p>
            <p class="kpi-sub"><strong>pH Care:</strong> ${esc(fert.ph_management)}</p>
          </div>

          <div class="card">
            <h3>💰 Cost Breakdown (${exp.land_area_ha} ha)</h3>
            <div id="dashCostChart" class="chart-box" style="min-height:170px;"></div>
            <p class="kpi-sub">Break-even selling price: <strong>${inr(prof.break_even_price_per_kg)}/kg</strong> (${inr(prof.break_even_price_per_kg * 100)}/quintal)</p>
          </div>
        </div>

        <div class="grid-2">
          <div class="card">
            <h3>⚖️ Latest Crop Prices & Nearby Mandis</h3>
            <div class="notice notice-info">${esc(srcInfo.notice || "Stored database records")}</div>
            ${mandi ? `<p><strong>Nearest Mandi:</strong> ${esc(mandi.nearest_mandi.mandi_name)} (${mandi.nearest_mandi.distance_km} km) — <strong>${inr(mandi.nearest_mandi.modal_price)}/qtl</strong></p>
            <p><strong>Highest Stored Modal Price:</strong> ${esc(mandi.highest_modal_price_mandi.mandi_name)} (${mandi.highest_modal_price_mandi.distance_km} km) — <strong>${inr(mandi.highest_modal_price_mandi.modal_price)}/qtl</strong></p>` : ""}
            <div class="table-wrap">
              <table>
                <thead><tr><th>Mandi</th><th>Crop</th><th>Distance</th><th>Modal Price</th><th>Updated</th></tr></thead>
                <tbody>
                  ${(d.latest_crop_prices || []).map(m => `
                    <tr>
                      <td><strong>${esc(m.mandi_name)}</strong><br><span class="kpi-sub">${esc(m.district)}, ${esc(m.state)}</span></td>
                      <td>${esc(m.commodity)}</td>
                      <td>${m.distance_km} km</td>
                      <td><strong>${inr(m.modal_price)}</strong> /qtl</td>
                      <td>${esc(m.observed_at)}<br><span class="badge badge-amber">${esc(m.data_source)}</span></td>
                    </tr>
                  `).join("")}
                </tbody>
              </table>
            </div>
          </div>

          <div class="card">
            <h3>🏪 Nearby Fertilizer Shops</h3>
            ${(d.nearby_fertilizer_shops || []).map(s => `
              <div class="card-soft" style="margin-bottom:10px;">
                <strong>${esc(s.shop_name)}</strong> <span class="badge badge-green">${s.distance_km} km</span><br>
                <span class="kpi-sub">${esc(s.shop_type)} • ${esc(s.address)}</span><br>
                <span class="kpi-sub">📞 ${esc(s.phone || "N/A")} • 🕒 ${esc(s.timings)}</span>
              </div>
            `).join("")}
          </div>
        </div>

        <div class="disclaimer-box">⚠️ ${esc(d.disclaimer)}</div>
      `;

      window.KisanCharts.renderBarChart($("dashSoilChart"), [
        { label: "Nitrogen (N)", value: soil.nutrients.N.value, color: "#1b5e20" },
        { label: "Phosphorus (P)", value: soil.nutrients.P.value, color: "#2e7d32" },
        { label: "Potassium (K)", value: soil.nutrients.K.value, color: "#558b2f" },
      ], { unit: " kg/ha" });

      window.KisanCharts.renderBarChart($("dashCostChart"), [
        { label: "Seeds", value: exp.seed_inr, color: "#2e7d32" },
        { label: "Fertilizers", value: exp.fertilizer_inr, color: "#43a047" },
        { label: "Labour", value: exp.labour_inr, color: "#d97706" },
        { label: "Irrigation", value: exp.irrigation_inr, color: "#0284c7" },
        { label: "Other", value: exp.other_inr, color: "#64748b" },
      ], { format: inr });

    } catch (err) {
      out.innerHTML = `<div class="notice notice-warn">Could not load dashboard: ${esc(err.message)}</div>`;
    }
  }

  function syncRecommendedCropToTabs(crop) {
    ["infoCrop", "soilCrop", "fertCrop", "mktCrop", "mandiCrop", "fyCrop", "profCrop"].forEach((id) => {
      const sel = $(id);
      if (!sel) return;
      const opt = Array.from(sel.options).find(o => o.value.toLowerCase() === crop.toLowerCase());
      if (opt) sel.value = opt.value;
    });
  }

  // 2. CROP RECOMMENDATION
  async function runCropRec() {
    const out = $("cropRecOutput");
    out.innerHTML = `<div class="card">Analyzing your soil and weather...</div>`;
    try {
      const payload = {
        N: Number($("recN").value),
        P: Number($("recP").value),
        K: Number($("recK").value),
        ph: Number($("recPh").value),
        temperature: Number($("recTemp").value),
        humidity: Number($("recHum").value),
        rainfall: Number($("recRain").value),
      };
      const q = new URLSearchParams({
        save_history: "true",
        state: $("dashState").value || "",
        district: $("dashDistrict").value || "",
        village_or_pin: $("dashPin").value || "",
        soil_type: $("dashSoilType").value || "loamy",
        land_area_ha: $("dashArea").value || "1.0",
      });
      const res = await apiFetch(`/predict?${q.toString()}`, { method: "POST", body: JSON.stringify(payload) });
      const topPct = Math.round(res.confidence * 100);
      out.innerHTML = `
        <div class="card">
          <h2>✅ Best Recommended Crop: ${esc(res.recommended_crop.toUpperCase())}</h2>
          <p>
            <span class="badge ${res.reliable ? "badge-green" : "badge-amber"}">
              ${res.reliable ? "Good Soil & Weather Fit" : "Review Cautions Below"} (${topPct}% suitability match)
            </span>
            &nbsp;
            <span class="badge badge-blue">Weather Stability: ${Math.round(res.stability * 100)}%</span>
          </p>
          ${res.warnings && res.warnings.length ? `<div class="notice notice-warn"><strong>Please Note:</strong> ${res.warnings.map(esc).join("; ")}</div>` : ""}
          <h3>Top 3 Suitable Crops for Your Field</h3>
          <div id="recTop3Chart" class="chart-box" style="min-height:130px;"></div>
          <div class="btn-row">
            <button class="btn btn-secondary" id="openInfoFromRecBtn">📘 See 10-Question Guide for ${esc(res.recommended_crop)}</button>
            <button class="btn btn-secondary" id="openMandiFromRecBtn">⚖️ Find Nearby Mandis for ${esc(res.recommended_crop)}</button>
          </div>
          <div class="disclaimer-box">⚠️ ${t("disclaimer_short")}</div>
        </div>
      `;
      window.KisanCharts.renderBarChart($("recTop3Chart"), res.top3.map(x => ({
        label: x.crop.toUpperCase(),
        value: Math.round(x.probability * 100),
      })), { unit: "% match" });

      $("openInfoFromRecBtn").onclick = () => {
        syncRecommendedCropToTabs(res.recommended_crop);
        switchPage("crop-info");
        loadCropInfo();
      };
      $("openMandiFromRecBtn").onclick = () => {
        syncRecommendedCropToTabs(res.recommended_crop);
        switchPage("mandis");
        searchMandis();
      };
    } catch (err) {
      out.innerHTML = `<div class="notice notice-warn">Error: ${esc(err.message)}</div>`;
    }
  }

  // 3. CROP INFORMATION (10 Farmer Questions)
  async function loadCropInfo() {
    const out = $("cropInfoOutput");
    const crop = $("infoCrop").value || "rice";
    const st = $("infoState").value || "Andhra Pradesh";
    const area = Number($("infoArea").value) || 1.0;
    out.innerHTML = `<div class="card">Loading complete 10-question guide for ${esc(crop)}...</div>`;
    try {
      const q = new URLSearchParams({
        state: st,
        soil_type: $("dashSoilType").value || "loamy",
        N: $("dashN").value || "70",
        P: $("dashP").value || "40",
        K: $("dashK").value || "40",
        ph: $("dashPh").value || "6.5",
        area_ha: String(area),
      });
      const d = await apiFetch(`/crops/info/${encodeURIComponent(crop)}?${q.toString()}`);
      const a = d.ten_farmer_answers;
      const s = a["2_soil_suitable"];
      const sea = a["3_best_season"];
      const fert = a["4_fertilizers"];
      const cost = a["5_cultivation_cost"];
      const yld = a["6_potential_yield"];
      const prof = a["7_expected_profit_or_loss"];
      const mnd = a["8_best_nearby_mandi"];
      const shops = a["9_where_to_buy_fertilizer"] || [];
      const risk = a["10_cultivation_risks"];

      out.innerHTML = `
        <div class="card">
          <h2>🌾 ${esc(d.display_name)} <span class="badge badge-green">${esc(d.category)}</span></h2>
          <p>${esc(d.summary)}</p>
        </div>

        <div class="qa-card">
          <div class="qa-q">${esc(t("q1"))}</div>
          <div>${esc(a["1_which_crop"])}</div>
        </div>

        <div class="qa-card">
          <div class="qa-q">${esc(t("q2"))}</div>
          ${s ? `<p><strong>Verdict:</strong> <span class="badge badge-green">${esc(s.verdict)} (${s.score_out_of_5}/5)</span> — ${esc(s.summary)}</p>` : "<p>Enter soil values in Soil Analysis to test exact suitability.</p>"}
        </div>

        <div class="qa-card">
          <div class="qa-q">${esc(t("q3"))}</div>
          <div><strong>Seasons:</strong> ${esc((sea.seasons || []).join(", "))} | <strong>Sowing:</strong> ${esc(sea.sowing)} | <strong>Harvesting:</strong> ${esc(sea.harvesting)}<br>
          <span class="kpi-sub">Temperature: ${esc(sea.temperature_range)} • Rainfall: ${esc(sea.rainfall_requirement)}</span></div>
        </div>

        <div class="qa-card">
          <div class="qa-q">${esc(t("q4"))}</div>
          <div><strong>Organic Options:</strong> ${(fert.organic || []).map(o => `${esc(o.name)} (${esc(o.application_rate)})`).join("; ")}</div>
          <div style="margin-top:6px;"><strong>Chemical Doses:</strong> ${(fert.chemical || []).map(c => `${esc(c.name)}: ${esc(c.application_rate)}`).join("; ")}</div>
        </div>

        <div class="qa-card">
          <div class="qa-q">${esc(t("q5"))}</div>
          <div>Total for ${cost.area_ha} ha (${cost.area_acres} acres): <strong>${inr(cost.total_cost_inr)}</strong>
          (Seed ${inr(cost.seed_inr)}, Fertilizer ${inr(cost.fertilizer_inr)}, Labour ${inr(cost.labour_inr)}, Irrigation ${inr(cost.irrigation_inr)}, Other ${inr(cost.other_inr)})</div>
        </div>

        <div class="qa-card">
          <div class="qa-q">${esc(t("q6"))}</div>
          <div>Indicative Yield Range: <strong>${yld.indicative_range_kg_per_ha[0]} – ${yld.indicative_range_kg_per_ha[1]} kg/ha</strong>
          (${yld.indicative_range_quintals_per_acre[0]} – ${yld.indicative_range_quintals_per_acre[1]} quintals/acre).
          <span class="kpi-sub">${esc(yld.note)}</span></div>
        </div>

        <div class="qa-card">
          <div class="qa-q">${esc(t("q7"))}</div>
          <div>Estimated Revenue: <strong>${inr(prof.estimated_revenue_inr)}</strong> − Expenses: <strong>${inr(prof.estimated_expenses_inr)}</strong>
          = <strong>${inr(prof.estimated_net_profit_inr)}</strong> (Break-even: ${inr(prof.break_even_price_per_kg)}/kg).
          <span class="kpi-sub">${esc(prof.note)}</span></div>
        </div>

        <div class="qa-card">
          <div class="qa-q">${esc(t("q8"))}</div>
          ${mnd ? `<div>Top stored mandi option: <strong>${esc(mnd.mandi_name)}</strong> (${esc(mnd.district)}, ${esc(mnd.state)}) — Modal Price: <strong>${inr(mnd.modal_price)}/qtl</strong> (${esc(mnd.data_source)}).</div>` : "<div>Check the Nearby Mandis tab for latest stored prices.</div>"}
        </div>

        <div class="qa-card">
          <div class="qa-q">${esc(t("q9"))}</div>
          <ul class="list-clean">
            ${shops.map(sh => `<li><strong>${esc(sh.shop_name)}</strong> (${esc(sh.shop_type)}) — ${esc(sh.address)} | 📞 ${esc(sh.phone)}</li>`).join("")}
          </ul>
        </div>

        <div class="qa-card">
          <div class="qa-q">${esc(t("q10"))}</div>
          <ul class="list-clean">
            ${(risk.practical_risks || []).map(r => `<li>${esc(r)}</li>`).join("")}
            ${(risk.major_diseases || []).map(ds => `<li><strong>Disease Risk — ${esc(ds.name)}:</strong> ${esc(ds.risk_level)}</li>`).join("")}
            ${(risk.major_pests || []).map(ps => `<li><strong>Pest Risk — ${esc(ps.name)}:</strong> ${esc(ps.risk_level)}</li>`).join("")}
          </ul>
        </div>

        <div class="disclaimer-box">⚠️ ${esc(d.disclaimer)}</div>
      `;
    } catch (err) {
      out.innerHTML = `<div class="notice notice-warn">Error: ${esc(err.message)}</div>`;
    }
  }

  // 4. SOIL ANALYSIS
  async function runSoilAnalysis() {
    const out = $("soilOutput");
    try {
      const payload = {
        target_crop: $("soilCrop").value || null,
        soil_type: $("soilType").value,
        N: Number($("soilN").value),
        P: Number($("soilP").value),
        K: Number($("soilK").value),
        ph: Number($("soilPh").value),
      };
      const d = await apiFetch("/soil/analyze", { method: "POST", body: JSON.stringify(payload) });
      const cs = d.crop_suitability;
      out.innerHTML = `
        <div class="card">
          <h2>🪨 Soil Health Summary (${esc(d.soil_type)} Soil)</h2>
          <p>
            <strong>Nitrogen:</strong> ${d.nutrients.N.value} (${esc(d.nutrients.N.level)}) &nbsp;|&nbsp;
            <strong>Phosphorus:</strong> ${d.nutrients.P.value} (${esc(d.nutrients.P.level)}) &nbsp;|&nbsp;
            <strong>Potassium:</strong> ${d.nutrients.K.value} (${esc(d.nutrients.K.level)}) &nbsp;|&nbsp;
            <strong>pH:</strong> ${d.ph.value} (${esc(d.ph.status)})
          </p>
          <div id="soilNutrientChart" class="chart-box" style="min-height:130px;"></div>
          ${cs ? `
            <h3>Suitability for ${esc(cs.crop)}: <span class="badge ${cs.verdict === "Suitable" ? "badge-green" : "badge-amber"}">${esc(cs.verdict)} (${cs.score_out_of_5}/5)</span></h3>
            <p>${esc(cs.summary)}</p>
            <div class="table-wrap">
              <table>
                <thead><tr><th>Parameter</th><th>Your Soil</th><th>Ideal Range</th><th>Status</th></tr></thead>
                <tbody>
                  ${cs.checks.map(c => `<tr><td>${esc(c.parameter)}</td><td>${esc(c.your_value)}</td><td>${esc(c.ideal_range)}</td><td><strong>${esc(c.status)}</strong></td></tr>`).join("")}
                </tbody>
              </table>
            </div>
          ` : ""}
          <p style="margin-top:12px;"><strong>Crops that naturally suit this soil & pH:</strong> ${(d.naturally_fitting_crops || []).map(c => `<span class="badge badge-blue" style="margin:2px;">${esc(c)}</span>`).join(" ")}</p>
          <ul class="list-clean">${(d.practical_soil_tips || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul>
        </div>
      `;
      window.KisanCharts.renderBarChart($("soilNutrientChart"), [
        { label: "Nitrogen (N)", value: d.nutrients.N.value, color: "#1b5e20" },
        { label: "Phosphorus (P)", value: d.nutrients.P.value, color: "#2e7d32" },
        { label: "Potassium (K)", value: d.nutrients.K.value, color: "#558b2f" },
      ], { unit: " kg/ha" });
    } catch (err) {
      out.innerHTML = `<div class="notice notice-warn">Error: ${esc(err.message)}</div>`;
    }
  }

  // 5. FERTILIZER RECOMMENDATIONS
  async function runFertilizer() {
    const out = $("fertOutput");
    try {
      const payload = {
        crop: $("fertCrop").value || "rice",
        soil_type: $("fertSoil").value,
        soil_ph: Number($("fertPh").value),
        N: Number($("fertN").value),
        P: Number($("fertP").value),
        K: Number($("fertK").value),
        area_ha: Number($("fertArea").value) || 1.0,
      };
      const d = await apiFetch("/fertilizer/recommend", { method: "POST", body: JSON.stringify(payload) });
      out.innerHTML = `
        <div class="card">
          <h2>🧪 Fertilizer Plan for ${esc(d.crop)} (${esc(d.soil_type)} soil, pH ${d.soil_ph})</h2>
          <div class="notice notice-good"><strong>pH Guidance:</strong> ${esc(d.ph_management)}</div>
          <div class="grid-2">
            <div>
              <h3>🌿 Organic & Bio-Fertilizers</h3>
              ${d.organic_fertilizers.map(o => `
                <div class="card-soft" style="margin-bottom:10px;">
                  <strong>${esc(o.name)}</strong> <span class="badge badge-green">${esc(o.type)}</span><br>
                  <span>Dose: ${esc(o.application_rate)}</span><br>
                  <span class="kpi-sub">${(o.benefits || []).map(esc).join(" • ")}</span>
                </div>
              `).join("")}
            </div>
            <div>
              <h3>⚗️ Chemical Fertilizers (Practical Bags)</h3>
              ${d.chemical_fertilizers.map(c => `
                <div class="card-soft" style="margin-bottom:10px;">
                  <strong>${esc(c.name)}</strong> <span class="badge badge-blue">${esc(c.npk_ratio)}</span><br>
                  <span><strong>Dose:</strong> ${esc(c.application_rate)}</span><br>
                  <span class="kpi-sub">${esc(c.purpose)}</span>
                </div>
              `).join("")}
            </div>
          </div>
          ${d.nutrient_deficiency_analysis.length ? `
            <h3>⚠️ Nutrient Deficiencies Detected</h3>
            <ul class="list-clean">
              ${d.nutrient_deficiency_analysis.map(df => `<li><strong>${esc(df.nutrient)} (${esc(df.status)}):</strong> ${(df.symptoms || []).map(esc).join(", ")}</li>`).join("")}
            </ul>
          ` : ""}
        </div>
      `;
    } catch (err) {
      out.innerHTML = `<div class="notice notice-warn">Error: ${esc(err.message)}</div>`;
    }
  }

  // 6. NEARBY FERTILIZER SHOPS
  async function searchShops() {
    const out = $("shopsOutput");
    out.innerHTML = `<div class="card">Searching nearby fertilizer shops...</div>`;
    try {
      const q = new URLSearchParams();
      if ($("shopState").value) q.set("state", $("shopState").value);
      if ($("shopDistrict").value) q.set("district", $("shopDistrict").value);
      if ($("shopPin").value.trim()) q.set("village_or_pin", $("shopPin").value.trim());
      if ($("shopQuery").value.trim()) q.set("fertilizer_query", $("shopQuery").value.trim());
      if ($("shopOrganic").value === "true") q.set("organic_only", "true");
      if (state.lat !== null && state.lon !== null) {
        q.set("latitude", String(state.lat));
        q.set("longitude", String(state.lon));
      }
      const d = await apiFetch(`/shops/nearby?${q.toString()}`);
      out.innerHTML = `
        <div class="card">
          <h3>📍 Nearby Fertilizer Shops from ${esc(d.farmer_location.town_or_village)}, ${esc(d.farmer_location.district)} (${d.total_shops} found)</h3>
          <div class="notice notice-info">${esc(d.tip)}</div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Shop Name & Type</th><th>Distance</th><th>Address & Timings</th><th>Available Fertilizers</th><th>Contact</th></tr></thead>
              <tbody>
                ${d.shops.map(s => `
                  <tr>
                    <td><strong>${esc(s.shop_name)}</strong><br><span class="badge badge-green">${esc(s.shop_type)}</span></td>
                    <td><strong>${s.distance_km} km</strong></td>
                    <td>${esc(s.address)}<br><span class="kpi-sub">🕒 ${esc(s.timings)}</span></td>
                    <td>${(s.available_fertilizers || []).map(f => `<span class="badge badge-blue" style="margin:2px;">${esc(f)}</span>`).join(" ")}</td>
                    <td>📞 ${esc(s.phone || "N/A")}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } catch (err) {
      out.innerHTML = `<div class="notice notice-warn">Error: ${esc(err.message)}</div>`;
    }
  }

  // 7. MARKET PRICES
  async function loadMarketPrices() {
    const out = $("marketOutput");
    out.innerHTML = `<div class="card">Loading stored market prices...</div>`;
    try {
      const q = new URLSearchParams();
      if ($("mktCrop").value) q.set("crop", $("mktCrop").value);
      if ($("mktState").value) q.set("state", $("mktState").value);
      q.set("days", $("mktDays").value || "365");
      const d = await apiFetch(`/market/current?${q.toString()}`);
      out.innerHTML = `
        <div class="card">
          <h3>💹 Market Prices (${esc(d.source)})</h3>
          <p class="kpi-sub">Latest stored observation date: <strong>${esc(d.observation_date || "N/A")}</strong></p>
          ${d.price_trend ? `<div class="notice notice-info">Trend over period: <strong>${esc(d.price_trend.trend)}</strong> (${d.price_trend.change_pct}% change | Average: ${inr(d.price_trend.avg_price)}/quintal)</div>` : ""}
          <div class="table-wrap">
            <table>
              <thead><tr><th>Market / Mandi</th><th>District & State</th><th>Crop</th><th>Min (₹/qtl)</th><th>Max (₹/qtl)</th><th>Modal (₹/qtl)</th><th>Date</th></tr></thead>
              <tbody>
                ${(d.current_prices || []).map(r => `
                  <tr>
                    <td><strong>${esc(r.market)}</strong></td>
                    <td>${esc(r.district)}, ${esc(r.state)}</td>
                    <td>${esc(r.crop)}</td>
                    <td>${inr(r.min_price)}</td>
                    <td>${inr(r.max_price)}</td>
                    <td><strong>${inr(r.modal_price)}</strong></td>
                    <td>${esc(r.date)}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
          <div class="disclaimer-box">⚠️ ${t("disclaimer_short")}</div>
        </div>
      `;
    } catch (err) {
      out.innerHTML = `<div class="notice notice-warn">Error: ${esc(err.message)}</div>`;
    }
  }

  // 8. NEARBY MANDIS (Section 20 Complete)
  async function searchMandis() {
    const out = $("mandisOutput");
    out.innerHTML = `<div class="card">Finding nearby mandis and calculating net selling returns...</div>`;
    try {
      const q = new URLSearchParams();
      if ($("mandiCrop").value) q.set("commodity", $("mandiCrop").value);
      if ($("mandiState").value) q.set("state", $("mandiState").value);
      if ($("mandiDistrict").value) q.set("district", $("mandiDistrict").value);
      if ($("mandiPin").value.trim()) q.set("village_or_pin", $("mandiPin").value.trim());
      if ($("mandiRadius").value) q.set("max_distance_km", $("mandiRadius").value);
      q.set("sort_by", $("mandiSort").value || "distance");
      q.set("quantity_quintals", $("mandiQty").value || "10");
      q.set("transport_cost_per_km", $("mandiTransportPerKm").value || "0");
      if ($("mandiFlatTransport").value.trim() !== "") {
        q.set("flat_transport_cost", $("mandiFlatTransport").value.trim());
      }
      if (state.lat !== null && state.lon !== null) {
        q.set("latitude", String(state.lat));
        q.set("longitude", String(state.lon));
      }

      const d = await apiFetch(`/mandis/nearby?${q.toString()}`);
      const ds = d.data_source_summary;
      const sup = d.selling_decision_support;
      const loc = d.farmer_location;

      // Populate manual price editor mandis dropdown
      const editSel = $("editMandiId");
      if (editSel && editSel.options.length === 0 && d.mandis.length) {
        d.mandis.forEach(m => {
          const opt = document.createElement("option");
          opt.value = m.mandi_id;
          opt.textContent = `${m.mandi_name} (${m.district}, ${m.state})`;
          editSel.appendChild(opt);
        });
      }

      out.innerHTML = `
        <div class="notice notice-info">
          <strong>Data Source:</strong> ${esc(ds.database_backend)} &nbsp;|&nbsp;
          <strong>Mode:</strong> ${ds.live_records_used ? "Verified Live Feed" : "Latest Stored Price (Not Live Real-Time)"}<br>
          <span>${esc(ds.notice || "")}</span>
        </div>

        ${sup ? `
          <div class="card">
            <h3>🚚 Selling Decision Support (${sup.quantity_quintals} Quintals)</h3>
            <div class="grid-3">
              <div class="card-soft">
                <div class="kpi-label">Highest Available Modal Price</div>
                <div class="kpi-value" style="font-size:1.2rem;">${inr(sup.highest_modal_price_mandi.modal_price)}/qtl</div>
                <div class="kpi-sub">${esc(sup.highest_modal_price_mandi.mandi_name)} (${sup.highest_modal_price_mandi.distance_km} km)<br>
                Transport: ${inr(sup.highest_modal_price_mandi.estimated_transport_cost)} • Net: <strong>${inr(sup.highest_modal_price_mandi.estimated_net_amount)}</strong></div>
              </div>
              <div class="card-soft">
                <div class="kpi-label">Nearest Market</div>
                <div class="kpi-value" style="font-size:1.2rem;">${sup.nearest_mandi.distance_km} km</div>
                <div class="kpi-sub">${esc(sup.nearest_mandi.mandi_name)} (${inr(sup.nearest_mandi.modal_price)}/qtl)<br>
                Transport: ${inr(sup.nearest_mandi.estimated_transport_cost)} • Net: <strong>${inr(sup.nearest_mandi.estimated_net_amount)}</strong></div>
              </div>
              <div class="card-soft" style="border:2px solid var(--primary);">
                <div class="kpi-label">Best Estimated Net Return (After Transport)</div>
                <div class="kpi-value" style="font-size:1.2rem;">${inr(sup.best_net_return_mandi.estimated_net_amount)}</div>
                <div class="kpi-sub">${esc(sup.best_net_return_mandi.mandi_name)} (${sup.best_net_return_mandi.distance_km} km)<br>
                Price diff vs nearest: ${inr(sup.price_difference_per_quintal)}/qtl</div>
              </div>
            </div>
            <div class="notice notice-good" style="margin-top:12px;">
              <strong>Recommendation:</strong> ${esc(sup.decision_summary)}
            </div>
            <div id="mandiNetChart" class="chart-box" style="min-height:150px;"></div>
          </div>
        ` : ""}

        <div class="card">
          <h3>📊 Mandi Price Comparison (${d.total_mandis} markets from ${esc(loc.town_or_village)}, ${esc(loc.state)})</h3>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Mandi</th>
                  <th>Distance</th>
                  <th>Min Price</th>
                  <th>Max Price</th>
                  <th>Modal Price</th>
                  <th>Updated</th>
                  <th>Est. Transport & Net Return</th>
                </tr>
              </thead>
              <tbody>
                ${d.mandis.map((m, idx) => `
                  <tr class="${sup && m.mandi_name === sup.best_net_return_mandi.mandi_name ? "highlight-row" : ""}">
                    <td>
                      <strong>${esc(m.mandi_name)}</strong> <span class="badge badge-blue">${esc(m.commodity)}</span><br>
                      <span class="kpi-sub">${esc(m.address)}</span><br>
                      <span class="kpi-sub">${esc(m.market_type)} ${m.contact_phone ? "• 📞 " + esc(m.contact_phone) : ""}</span>
                    </td>
                    <td><strong>${m.distance_km} km</strong></td>
                    <td>${inr(m.min_price)}</td>
                    <td>${inr(m.max_price)}</td>
                    <td><strong>${inr(m.modal_price)}</strong>/qtl<br><span class="kpi-sub">${inr(m.price_per_kg)}/kg</span></td>
                    <td>
                      ${esc(m.observed_at)}<br>
                      <span class="badge ${m.is_live ? "badge-green" : "badge-amber"}">${esc(m.data_source)}</span><br>
                      <span class="kpi-sub">${esc(m.delay_note)}</span>
                    </td>
                    <td>
                      Transport: ${inr(m.estimated_transport_cost)}<br>
                      <strong>Net: ${inr(m.estimated_net_amount)}</strong>
                    </td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
          <div class="disclaimer-box">⚠️ ${esc(d.disclaimer)}</div>
        </div>
      `;

      if (d.mandis.length) {
        window.KisanCharts.renderBarChart($("mandiNetChart"), d.mandis.slice(0, 6).map(m => ({
          label: `${m.mandi_name} (${m.distance_km} km)`,
          value: m.estimated_net_amount,
          color: sup && m.mandi_name === sup.best_net_return_mandi.mandi_name ? "#1b5e20" : "#66bb6a",
        })), { format: inr });
      }
    } catch (err) {
      out.innerHTML = `<div class="notice notice-warn">Error: ${esc(err.message)}</div>`;
    }
  }

  async function saveManualMandiPrice() {
    const msgEl = $("manualSaveMsg");
    try {
      const payload = {
        mandi_id: Number($("editMandiId").value),
        commodity: $("editCommodity").value.trim().toLowerCase(),
        min_price: Number($("editMinP").value),
        max_price: Number($("editMaxP").value),
        modal_price: Number($("editModalP").value),
      };
      const res = await apiFetch("/mandis/price-entry", { method: "POST", body: JSON.stringify(payload) });
      msgEl.textContent = `Saved record #${res.record_id} (${res.data_source}). Refreshing table...`;
      searchMandis();
    } catch (err) {
      msgEl.textContent = `Error: ${err.message}`;
    }
  }

  // 9. FIVE-YEAR PRICE COMPARISON
  async function loadFiveYear() {
    const out = $("fiveYearOutput");
    out.innerHTML = `<div class="card">Loading 5-year historical prices from MySQL...</div>`;
    try {
      const crop = $("fyCrop").value || "rice";
      const st = $("fyState").value || "Andhra Pradesh";
      const d = await apiFetch(`/market/history/5year?crop=${encodeURIComponent(crop)}&state=${encodeURIComponent(st)}`);
      if (!d.data_sufficient) {
        out.innerHTML = `<div class="notice notice-warn">${esc(d.message)} (Source: ${esc(d.source)})</div>`;
        return;
      }
      out.innerHTML = `
        <div class="card">
          <h3>📈 Five-Year Price Comparison: ${esc(d.crop.toUpperCase())} in ${esc(d.state)} (${esc(d.period)})</h3>
          <p>
            <span class="badge badge-blue">Overall Trend: ${esc(d.overall_trend)} (${d.five_year_change_pct}%)</span>
            &nbsp; <span class="badge badge-green">Records: ${d.total_records}</span>
            &nbsp; <span class="kpi-sub">Source: ${esc(d.source)}</span>
          </p>
          <div id="fyLineChart" class="chart-box"></div>
          <div class="table-wrap" style="margin-top:14px;">
            <table>
              <thead><tr><th>Year</th><th>Average Modal (₹/qtl)</th><th>Lowest (₹/qtl)</th><th>Highest (₹/qtl)</th><th>Records</th></tr></thead>
              <tbody>
                ${(d.yearly_data || []).map(y => `
                  <tr>
                    <td><strong>${y.year}</strong></td>
                    <td><strong>${inr(y.mean)}</strong></td>
                    <td>${inr(y.min)}</td>
                    <td>${inr(y.max)}</td>
                    <td>${y.count}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
          <div class="disclaimer-box">⚠️ Historical prices are stored records for planning only and do not guarantee future prices.</div>
        </div>
      `;
      const pts = (d.monthly_series || []).map(m => ({ label: m.date.slice(0, 7), value: m.modal_price }));
      window.KisanCharts.renderLineChart($("fyLineChart"), pts);
    } catch (err) {
      out.innerHTML = `<div class="notice notice-warn">Error: ${esc(err.message)}</div>`;
    }
  }

  // 10. PROFIT ESTIMATOR
  async function calculateProfit(compareAll = false) {
    const out = $("profitOutput");
    try {
      const unit = $("profUnit").value;
      const rawArea = Number($("profArea").value) || 1.0;
      const areaHa = unit === "acre" ? rawArea / 2.47105 : rawArea;
      const payload = {
        crop: compareAll ? "compare" : ($("profCrop").value || "rice"),
        land_area_ha: Number(areaHa.toFixed(4)),
        expected_yield_per_ha: Number($("profYield").value) || 0,
        market_price_per_kg: Number($("profPrice").value) || 0,
        seed_cost_per_ha: Number($("profSeed").value) || 0,
        fertilizer_cost_per_ha: Number($("profFert").value) || 0,
        labour_cost_per_ha: Number($("profLab").value) || 0,
        irrigation_cost_per_ha: Number($("profIrr").value) || 0,
        other_cost_per_ha: Number($("profOther").value) || 0,
      };
      const d = await apiFetch("/profit/estimate", { method: "POST", body: JSON.stringify(payload) });

      if (compareAll) {
        const sorted = [...d.estimates].sort((a, b) => b.net_profit - a.net_profit);
        out.innerHTML = `
          <div class="card">
            <h3>📊 Crop Profit Comparison (${rawArea} ${esc(unit)}) — Best Indicative Net Return: ${esc(d.best_crop)}</h3>
            <div id="profCompareChart" class="chart-box"></div>
            <div class="table-wrap" style="margin-top:12px;">
              <table>
                <thead><tr><th>Crop</th><th>Total Yield (kg)</th><th>Est. Revenue</th><th>Est. Expenses</th><th>Est. Net Profit</th><th>Break-even (₹/kg)</th></tr></thead>
                <tbody>
                  ${sorted.map(e => `
                    <tr class="${e.crop === d.best_crop ? "highlight-row" : ""}">
                      <td><strong>${esc(e.crop)}</strong></td>
                      <td>${Number(e.total_yield_kg).toLocaleString("en-IN")}</td>
                      <td>${inr(e.total_revenue)}</td>
                      <td>${inr(e.total_expenses)}</td>
                      <td style="color:${e.net_profit >= 0 ? "var(--primary)" : "var(--danger)"};font-weight:700;">${inr(e.net_profit)}</td>
                      <td>${inr(e.break_even_price_per_kg)}</td>
                    </tr>
                  `).join("")}
                </tbody>
              </table>
            </div>
            <div class="disclaimer-box">⚠️ ${t("disclaimer_short")}</div>
          </div>
        `;
        window.KisanCharts.renderBarChart($("profCompareChart"), sorted.slice(0, 8).map(e => ({
          label: e.crop,
          value: e.net_profit,
        })), { format: inr });
      } else {
        const e = d.estimates[0];
        const pos = e.net_profit >= 0;
        out.innerHTML = `
          <div class="card">
            <h3>💰 Profit & Expense Estimate for ${esc(e.crop)} (${rawArea} ${esc(unit)})</h3>
            <div class="grid-4">
              <div class="kpi-card"><div class="kpi-label">Expected Yield</div><div class="kpi-value">${Number(e.total_yield_kg).toLocaleString("en-IN")} kg</div></div>
              <div class="kpi-card"><div class="kpi-label">Estimated Revenue</div><div class="kpi-value">${inr(e.total_revenue)}</div></div>
              <div class="kpi-card"><div class="kpi-label">Total Expenses</div><div class="kpi-value">${inr(e.total_expenses)}</div></div>
              <div class="kpi-card"><div class="kpi-label">Estimated ${pos ? "Net Profit" : "Net Loss"}</div><div class="kpi-value" style="color:${pos ? "var(--primary)" : "var(--danger)"}">${inr(e.net_profit)}</div></div>
            </div>
            <p style="margin-top:12px;"><strong>Break-even selling price:</strong> ${inr(e.break_even_price_per_kg)}/kg (${inr(e.break_even_price_per_kg * 100)}/quintal) &nbsp;|&nbsp; <strong>Profit Margin:</strong> ${e.profit_margin_pct}%</p>
            <div id="profSingleChart" class="chart-box" style="min-height:160px;"></div>
            <div class="disclaimer-box">⚠️ ${t("disclaimer_short")}</div>
          </div>
        `;
        window.KisanCharts.renderBarChart($("profSingleChart"), [
          { label: "Seeds", value: e.seed_expenses, color: "#2e7d32" },
          { label: "Fertilizer", value: e.fertilizer_expenses, color: "#43a047" },
          { label: "Labour", value: e.labour_expenses, color: "#d97706" },
          { label: "Irrigation", value: e.irrigation_expenses, color: "#0284c7" },
          { label: "Other", value: e.other_expenses, color: "#64748b" },
        ], { format: inr });
      }
    } catch (err) {
      out.innerHTML = `<div class="notice notice-warn">Error: ${esc(err.message)}</div>`;
    }
  }

  // 11. PREDICTION HISTORY
  async function loadHistory() {
    const out = $("historyOutput");
    out.innerHTML = `<div class="card">Loading saved prediction history...</div>`;
    try {
      const d = await apiFetch("/history");
      const rows = d.records || [];
      if (!rows.length) {
        out.innerHTML = `<div class="card"><p>No saved predictions yet. Use <strong>Farmer Dashboard</strong> or <strong>Crop Recommendation</strong> to save your first plan.</p></div>`;
        return;
      }
      out.innerHTML = `
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead><tr><th>Date</th><th>Location</th><th>Soil (N/P/K, pH)</th><th>Recommended Crop</th><th>Match</th><th>Est. Profit</th><th>Action</th></tr></thead>
              <tbody>
                ${rows.map(r => `
                  <tr>
                    <td>${esc(r.created_at)}</td>
                    <td>${esc(r.district || "-")}, ${esc(r.state || "-")} ${r.village_or_pin ? "(" + esc(r.village_or_pin) + ")" : ""}</td>
                    <td>${esc(r.soil_type)} (${r.N}/${r.P}/${r.K}, pH ${r.ph})</td>
                    <td><strong>${esc(r.recommended_crop)}</strong></td>
                    <td>${Math.round(r.confidence * 100)}%</td>
                    <td>${r.estimated_profit_inr !== null ? inr(r.estimated_profit_inr) : "—"}</td>
                    <td><button class="btn btn-danger" onclick="window.__deleteHistory(${r.id})">Delete</button></td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    } catch (err) {
      out.innerHTML = `<div class="notice notice-warn">Error: ${esc(err.message)}</div>`;
    }
  }

  window.__deleteHistory = async (id) => {
    await apiFetch(`/history/${id}`, { method: "DELETE" });
    loadHistory();
  };

  async function init() {
    // Wire sidebar & menu
    $("menuToggle").onclick = () => $("sidebar").classList.toggle("open");
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.onclick = () => switchPage(btn.getAttribute("data-page"));
    });
    $("langSelect").onchange = (e) => applyLang(e.target.value);
    $("dashArea").oninput = () => {
      const ha = Number($("dashArea").value) || 0;
      $("dashAreaHint").textContent = `${ha} ha = ${(ha * 2.471).toFixed(2)} acres`;
    };

    try {
      const [statusResp, statesResp, cropsResp] = await Promise.all([
        apiFetch("/system/status"),
        apiFetch("/locations/states"),
        apiFetch("/crops/list"),
      ]);

      $("dbStatusPill").textContent = statusResp.database.backend === "mysql"
        ? "DB: MySQL Connected"
        : "DB: Local Stored Mode";

      state.states = statesResp.states || [];
      state.crops = cropsResp.crops || [];

      const stateSelectors = ["dashState", "infoState", "shopState", "mktState", "mandiState", "fyState"];
      stateSelectors.forEach((id) => {
        const sel = $(id);
        if (!sel) return;
        sel.innerHTML = id === "mktState" ? `<option value="">All States</option>` : "";
        state.states.forEach((s) => {
          const opt = document.createElement("option");
          opt.value = s;
          opt.textContent = s;
          sel.appendChild(opt);
        });
        if (state.states.includes("Andhra Pradesh") && id !== "mktState") {
          sel.value = "Andhra Pradesh";
        }
      });

      const cropSelectors = ["infoCrop", "soilCrop", "fertCrop", "mktCrop", "mandiCrop", "fyCrop", "profCrop"];
      cropSelectors.forEach((id) => {
        const sel = $(id);
        if (!sel) return;
        if (id === "soilCrop") sel.innerHTML = `<option value="">-- Just Check Soil Health --</option>`;
        else if (id === "mandiCrop") sel.innerHTML = `<option value="">All Commodities</option>`;
        else sel.innerHTML = "";

        state.crops.forEach((c) => {
          const opt = document.createElement("option");
          opt.value = c.id;
          opt.textContent = c.name;
          sel.appendChild(opt);
        });
        if (id !== "soilCrop") sel.value = "rice";
      });

      await Promise.all([
        populateDistricts("dashState", "dashDistrict", "Kurnool"),
        populateDistricts("shopState", "shopDistrict", "Kurnool"),
        populateDistricts("mandiState", "mandiDistrict", "Kurnool"),
      ]);

      $("dashState").onchange = () => populateDistricts("dashState", "dashDistrict");
      $("shopState").onchange = () => populateDistricts("shopState", "shopDistrict");
      $("mandiState").onchange = () => populateDistricts("mandiState", "mandiDistrict");

      // Button events
      $("dashGpsBtn").onclick = () => requestGpsLocation("dashGpsStatus", () => loadDashboard(false));
      $("dashRunBtn").onclick = () => loadDashboard(true);
      $("recSubmitBtn").onclick = runCropRec;
      $("infoLoadBtn").onclick = loadCropInfo;
      $("soilAnalyzeBtn").onclick = runSoilAnalysis;
      $("fertSubmitBtn").onclick = runFertilizer;
      $("shopGpsBtn").onclick = () => requestGpsLocation("dashGpsStatus", () => searchShops());
      $("shopSearchBtn").onclick = searchShops;
      $("mktSearchBtn").onclick = loadMarketPrices;
      $("mandiGpsBtn").onclick = () => requestGpsLocation("mandiGpsStatus", () => searchMandis());
      $("mandiSearchBtn").onclick = searchMandis;
      $("mandiSort").onchange = searchMandis;
      $("mandiToggleEditBtn").onclick = () => {
        const p = $("mandiManualPanel");
        p.style.display = p.style.display === "none" ? "block" : "none";
      };
      $("saveManualPriceBtn").onclick = saveManualMandiPrice;
      $("fyLoadBtn").onclick = loadFiveYear;
      $("profCalcBtn").onclick = () => calculateProfit(false);
      $("profCompareBtn").onclick = () => calculateProfit(true);
      $("histRefreshBtn").onclick = loadHistory;

      await loadDashboard(false);
    } catch (err) {
      $("dashboardOutput").innerHTML = `<div class="notice notice-warn">Initialization error: ${esc(err.message)}</div>`;
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
