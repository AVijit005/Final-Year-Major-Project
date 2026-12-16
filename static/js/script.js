var startButton = document.querySelector("#startQuiz");
var timer = document.querySelector("#timer");
var mainContent = document.querySelector("#mainContent");
var questionEl = document.querySelector("#title");
var quizContent = document.querySelector("#quizContent");
var resultMsg = document.querySelector("#answerMsg");
var completeTest = document.querySelector("#completeTest");

var examConfig = window.EXAM_CONFIG || {};
var questionsList = window.questions || (typeof questions !== 'undefined' ? questions : []);
var secondsLeft = typeof examConfig.remaining_seconds === 'number' ? examConfig.remaining_seconds : 300;
var questionIndex = 0;
var totalQuestions = questionsList.length;
var userAnswers = [];
var ans = '';
var choiceArray = [], divArray = [];
var examSubmitted = false;
var isProcessingAnswer = false;
var transitionTimeout = null;
var timeInterval = null;

function getCsrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute('content') : '';
}

for (var i = 0; i < 4; i++) {
    var dv = document.createElement("div");
    var ch = document.createElement("button");
    ch.setAttribute("data-index", i);
    ch.setAttribute("class", "btn rounded-pill mb-2 option-btn");
    ch.setAttribute("style", "background:#5f9ea0; color: #fff; width: 100%; text-align: left; padding: 10px 20px; transition: background 0.2s;");
    choiceArray.push(ch);
    divArray.push(dv);
}

function startQuiz() {
    if (startButton) {
        startButton.disabled = true;
        startButton.style.display = "none";
    }
    startTimer();
    buildQuestion();
}

function formatTime(secs) {
    var m = Math.floor(Math.max(0, secs) / 60);
    var s = Math.max(0, secs) % 60;
    return (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
}

function stopTimer() {
    if (timeInterval) {
        clearInterval(timeInterval);
        timeInterval = null;
    }
}

function startTimer() {
    if (timer) {
        timer.textContent = "Time : " + formatTime(secondsLeft);
    }
    if (secondsLeft <= 0) {
        handleTimeUp();
        return;
    }
    timeInterval = setInterval(function () {
        secondsLeft--;
        if (timer) {
            timer.textContent = "Time : " + formatTime(secondsLeft);
        }
        if (secondsLeft <= 0) {
            handleTimeUp();
        }
    }, 1000);
}

function handleTimeUp() {
    stopTimer();
    if (transitionTimeout) clearTimeout(transitionTimeout);
    if (resultMsg) resultMsg.style.display = "none";
    if (quizContent) quizContent.style.display = "none";
    if (timer) timer.textContent = "Time's up!";
    viewResult();
    if (!examSubmitted) {
        submitExam();
    }
}

function buildQuestion() {
    if (examSubmitted) {
        viewResult();
        return;
    }
    if (questionIndex >= totalQuestions) {
        stopTimer();
        viewResult();
        return;
    }
    isProcessingAnswer = false;
    if (questionEl) questionEl.style.display = "none";
    if (mainContent) mainContent.style.display = "none";
    if (quizContent) quizContent.style.display = "none";

    var q = questionsList[questionIndex];
    ans = '';
    if (questionEl) {
        questionEl.textContent = "Q" + (questionIndex + 1) + ": " + q.title;
        questionEl.setAttribute("class", "text-start");
        questionEl.style.display = "block";
    }
    if (quizContent) {
        quizContent.innerHTML = "";
        for (var j = 0; j < 4; j++) {
            var idx = choiceArray[j].getAttribute("data-index");
            var optionText = (q.choices[parseInt(idx, 10)] || "");
            choiceArray[j].disabled = false;
            choiceArray[j].style.opacity = "1";
            choiceArray[j].textContent = (parseInt(idx, 10) + 1) + ". " + optionText.trim();
            divArray[j].appendChild(choiceArray[j]);
            quizContent.appendChild(divArray[j]);
        }
        quizContent.style.display = "block";
    }
}

if (quizContent) {
    quizContent.addEventListener("click", function (event) {
        var element = event.target;
        if (!element.classList.contains("option-btn") || isProcessingAnswer) {
            return;
        }
        isProcessingAnswer = true;
        choiceArray.forEach(function (btn) {
            btn.disabled = true;
            btn.style.opacity = "0.7";
        });
        var chosen = parseInt(element.getAttribute("data-index"), 10);
        userAnswers[questionIndex] = chosen;
        if (resultMsg) {
            resultMsg.textContent = "Answer recorded.";
            resultMsg.style.color = "#28a745";
            resultMsg.style.fontWeight = "bold";
            resultMsg.style.display = "block";
        }
        transitionTimeout = setTimeout(function () {
            if (resultMsg) resultMsg.style.display = "none";
            if (examSubmitted) return;
            questionIndex++;
            buildQuestion();
        }, 300);
    });
}

function submitExam() {
    if (examSubmitted) return;
    examSubmitted = true;
    stopTimer();
    if (transitionTimeout) clearTimeout(transitionTimeout);

    var submitBtn = document.querySelector("#submitTestBtn");
    if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = "Submitting exam...";
    }
    $.ajax({
        type: "POST",
        url: "/exam/submit",
        contentType: "application/json",
        headers: {"X-CSRFToken": getCsrfToken()},
        data: JSON.stringify({answers: userAnswers}),
        success: function (response) {
            if (response && response.link && response.id) {
                window.location.href = "/" + response.link + "/" + encodeURIComponent(response.id);
            } else {
                window.location.href = "/";
            }
        },
        error: function (xhr, status, error) {
            console.error("Exam submission failed:", error);
            if (resultMsg) {
                resultMsg.textContent = "Submission failed. Please check your connection and try again.";
                resultMsg.style.color = "#dc3545";
                resultMsg.style.display = "block";
            }
            examSubmitted = false;
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.textContent = "Retry Submit Exam";
            }
        }
    });
}

function viewResult() {
    stopTimer();
    if (mainContent) mainContent.style.display = "none";
    if (quizContent) quizContent.style.display = "none";
    if (resultMsg) resultMsg.style.display = "none";
    if (questionEl) {
        questionEl.textContent = "Great Job! Your Test is Completed!";
        questionEl.style.display = "block";
    }
    if (completeTest && !document.querySelector("#submitTestBtn")) {
        var scoreButton = document.createElement("button");
        scoreButton.id = "submitTestBtn";
        scoreButton.setAttribute("class", "btn rounded-pill mb-2 ms-3 mt-2 btn-success");
        scoreButton.textContent = "Submit Exam";
        completeTest.appendChild(scoreButton);
        scoreButton.addEventListener("click", function () {
            submitExam();
        });
    }
}

$(document).ready(function () {
    if (startButton) {
        startButton.addEventListener("click", function () {
            startButton.disabled = true;
            var finishStart = function () { startQuiz(); };
            $.ajax({
                type: "POST",
                url: "/exam/start",
                contentType: "application/json",
                headers: {"X-CSRFToken": getCsrfToken()},
                data: JSON.stringify({}),
                success: function (response) {
                    if (response && typeof response.remaining_seconds === 'number') {
                        secondsLeft = response.remaining_seconds;
                    }
                    finishStart();
                },
                error: function (xhr, status, error) {
                    console.error("Exam start failed:", error);
                    startButton.disabled = false;
                    if (resultMsg) {
                        resultMsg.textContent = "Could not start proctoring. Please retry.";
                        resultMsg.style.color = "#dc3545";
                        resultMsg.style.display = "block";
                    }
                }
            });
        });
    }
});
