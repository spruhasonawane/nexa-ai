async function api(url, method="GET", body=null) {
  const opts = { method, headers: {} };
  if (body) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

// ------- Tasks -------
async function loadTasks() {
  const list = document.getElementById("taskList");
  if (!list) return;
  list.innerHTML = "Loading...";
  try {
    const tasks = await api("/api/tasks");
    list.innerHTML = "";
    tasks.forEach(t => {
      const li = document.createElement("li");
      li.className = "list-item";
      li.innerHTML = `<span>${t.task} <small>${t.created_at}</small></span>
                      <button onclick="deleteTask(${t.id})">Delete</button>`;
      list.appendChild(li);
    });
  } catch (e) {
    list.innerHTML = e.message;
  }
}

async function addTask() {
  const input = document.getElementById("taskInput");
  const task = input.value.trim();
  if (!task) return;
  await api("/api/tasks", "POST", { task });
  input.value = "";
  loadTasks();
}

async function deleteTask(id) {
  await api(`/api/tasks/${id}`, "DELETE");
  loadTasks();
}

// ------- Weather -------
async function getWeather() {
  const box = document.getElementById("weatherBox");
  const city = document.getElementById("cityInput").value.trim();
  box.textContent = "Loading...";
  try {
    const w = await api(`/api/weather?city=${encodeURIComponent(city)}`);
    box.textContent = `${w.city}: ${w.desc}, ${w.temp}°C`;
  } catch (e) {
    box.textContent = e.message;
  }
}

// ------- Chat -------
async function sendChat() {
  const box = document.getElementById("chatReply");
  const prompt = document.getElementById("chatPrompt").value.trim();
  box.textContent = "Thinking...";
  try {
    const r = await api("/api/chat", "POST", { prompt });
    box.textContent = r.reply;
  } catch (e) {
    box.textContent = e.message;
  }
}

// ------- Image -------
async function generateImage() {
  const box = document.getElementById("imgResult");
  const prompt = document.getElementById("imgPrompt").value.trim();
  box.textContent = "Generating...";
  try {
    const r = await api("/api/image", "POST", { prompt });
    box.innerHTML = `<img src="/generated/${r.filename}" style="max-width:100%;border-radius:12px;">`;
  } catch (e) {
    box.textContent = e.message;
  }
}

// ------- Automation -------
async function runAction(action) {
  const box = document.getElementById("autoResult");
  box.textContent = "Running...";
  try {
    const r = await api("/api/automation", "POST", { action });
    box.innerHTML = `✅ ${r.message}` + (r.filename ? `<br><img src="/generated/${r.filename}" style="max-width:100%;border-radius:12px;">` : "");
  } catch (e) {
    box.textContent = e.message;
  }
}
