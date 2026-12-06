let weatherChart = null;

function addMessage(message, type) {
    const chatbox = document.getElementById("chatbox");
    const div = document.createElement("div");

    div.className = "message " + type;
    div.textContent = message;

    chatbox.appendChild(div);
    chatbox.scrollTop = chatbox.scrollHeight;

    return div;
}

function suggest(question) {
    document.getElementById("question").value = question;
    sendMessage();
}

async function sendMessage() {
    const input = document.getElementById("question");
    const question = input.value.trim();

    if (!question) return;

    addMessage(question, "user");
    input.value = "";

    const loading = addMessage("⏳ Checking weather information...", "bot");

    try {
        const response = await fetch("/api/chat", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ question: question })
        });

        const data = await response.json();
        loading.remove();

        if (!response.ok) {
            addMessage("❌ " + (data.error || "Unable to get weather."), "bot");
            return;
        }

        addMessage("🌍 " + data.location + "\n\n" + data.answer, "bot");

        updateDashboard(data);
        updateForecast(data.daily);
        updateAlerts(data);

    } catch (error) {
        loading.remove();
        addMessage(
            "❌ Cannot connect to the server. Please check Flask.",
            "bot"
        );
    }
}

function updateDashboard(data) {
    document.getElementById("temperature").textContent =
        data.temperature + "°C";

    document.getElementById("humidity").textContent =
        data.humidity + "%";

    document.getElementById("wind").textContent =
        data.wind + " km/h";

    document.getElementById("condition").textContent =
        data.condition;
}

function updateForecast(daily) {
    const list = document.getElementById("forecastList");
    list.innerHTML = "";

    daily.time.forEach((date, i) => {
        const card = document.createElement("div");
        card.className = "day-card";

        const title = document.createElement("strong");
        title.textContent = date;

        const condition = document.createElement("div");
        condition.textContent = "Weather code: " + daily.weather_code[i];

        const temp = document.createElement("div");
        temp.textContent =
            "🌡 " + daily.temperature_2m_min[i] + "°C - " +
            daily.temperature_2m_max[i] + "°C";

        const rain = document.createElement("div");
        rain.textContent =
            "🌧 Rain chance: " +
            daily.precipitation_probability_max[i] + "%";

        card.append(title, condition, temp, rain);
        list.appendChild(card);
    });

    if (weatherChart) {
        weatherChart.destroy();
    }

    const ctx = document.getElementById("weatherChart");

    weatherChart = new Chart(ctx, {
        type: "line",
        data: {
            labels: daily.time,
            datasets: [
                {
                    label: "Maximum temperature °C",
                    data: daily.temperature_2m_max,
                    borderColor: "#e99a28",
                    backgroundColor: "rgba(233,154,40,0.12)",
                    fill: true,
                    tension: 0.4
                },
                {
                    label: "Minimum temperature °C",
                    data: daily.temperature_2m_min,
                    borderColor: "#3277d5",
                    tension: 0.4
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: true
        }
    });
}

function updateAlerts(data) {
    const daily = data.daily;
    const rainChance = daily.precipitation_probability_max[0];
    const wind = data.wind;

    let message = "Current weather: " + data.condition + ".";

    if (rainChance >= 60) {
        message += " High chance of rain today. Carry an umbrella.";
    } else if (rainChance >= 30) {
        message += " There is some chance of rain today.";
    } else {
        message += " No high rain probability indicated today.";
    }

    if (wind >= 40) {
        message += " Strong winds are indicated. Take care outdoors.";
    }

    document.getElementById("alertText").textContent = message;
}

// Voice input using browser speech recognition
function startVoice() {
    const SpeechRecognition =
        window.SpeechRecognition ||
        window.webkitSpeechRecognition;

    if (!SpeechRecognition) {
        alert("Voice recognition is not supported in this browser. Try Chrome.");
        return;
    }

    const recognition = new SpeechRecognition();

    recognition.lang = "en-IN";
    recognition.interimResults = false;

    recognition.onresult = function(event) {
        document.getElementById("question").value =
            event.results[0][0].transcript;

        sendMessage();
    };

    recognition.onerror = function() {
        alert("Voice input failed. Please try again.");
    };

    recognition.start();
}