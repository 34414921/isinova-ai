
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { VRMLoaderPlugin } from "@pixiv/three-vrm";

// ==========================================
// IŞINOVA AI - USER IDENTITY
// ==========================================

function createId() {
    if (crypto.randomUUID) {
        return crypto.randomUUID();
    }

    return "isinova-" + Date.now() + "-" + Math.random().toString(16).slice(2);
}

let userId = localStorage.getItem("isinova_user_id");
let sessionId = localStorage.getItem("isinova_session_id");

if (!userId) {
    userId = createId();
    localStorage.setItem("isinova_user_id", userId);
}

if (!sessionId) {
    sessionId = createId();
    localStorage.setItem("isinova_session_id", sessionId);
}

// ==========================================
// DOM ELEMENTS
// ==========================================

const chatForm = document.getElementById("chatForm");
const messageInput = document.getElementById("messageInput");
const chatMessages = document.getElementById("chatMessages");
const sendButton = document.getElementById("sendButton");

const micButton = document.getElementById("micButton");
const micIcon = document.getElementById("micIcon");
const recordingStatus = document.getElementById("recordingStatus");
const chatStatus = document.getElementById("chatStatus");

const avatarCanvas = document.getElementById("avatarCanvas");
const avatarStage = document.getElementById("avatarStage");

const avatarLoading = document.getElementById("avatarLoading");
const avatarStatusText = document.getElementById("avatarStatusText");

// ==========================================
// THREE.JS SCENE
// ==========================================

let scene;
let camera;
let renderer;
let clock;

let currentVRM = null;
let headBone = null;

const pointer = new THREE.Vector2(0, 0);

let blinkTimer = 2;
let blinkDuration = 0;

// ==========================================
// SPEECH STATE
// ==========================================

let isSpeaking = false;
let speechTimer = 0;

let currentAudio = null;

let audioContext = null;
let audioAnalyser = null;
let audioSourceNode = null;
let audioDataArray = null;

let speechAmplitude = 0;

const mouthVowels = ["aa", "oh", "ee", "ih", "ou"];

// ==========================================
// IŞINOVA AI - SES / SESSİZ MOD
// ==========================================

const soundToggle = document.getElementById("soundToggle");
const soundToggleIcon = document.getElementById("soundToggleIcon");
const soundToggleText = document.getElementById("soundToggleText");

let isMuted = localStorage.getItem("isinova_muted") === "true";

function updateSoundUI() {
    if (!soundToggle) return;

    soundToggle.setAttribute("aria-pressed", String(isMuted));

    soundToggle.setAttribute(
        "aria-label",
        isMuted ? "Sesi aç" : "Sesi kapat"
    );

    soundToggle.title = isMuted
        ? "Sesi aç"
        : "Sessiz modu aç";

    if (soundToggleIcon) {
        soundToggleIcon.textContent = isMuted ? "🔇" : "🔊";
    }

    if (soundToggleText) {
        soundToggleText.textContent = isMuted
            ? "Sessiz mod"
            : "Ses açık";
    }
}

if (soundToggle) {
    soundToggle.addEventListener("click", () => {
        isMuted = !isMuted;

        localStorage.setItem(
            "isinova_muted",
            String(isMuted)
        );

        if (isMuted) {
            stopVoicePlayback();
        }

        updateSoundUI();
    });
}

updateSoundUI();

// ==========================================
// MICROPHONE / STT STATE
// ==========================================

let mediaRecorder = null;
let microphoneStream = null;
let recordedChunks = [];

let isRecording = false;
let isTranscribing = false;
let isChatBusy = false;

let recordingStartedAt = 0;

const MAX_RECORDING_SIZE = 15 * 1024 * 1024;

// ==========================================
// UI STATUS HELPERS
// ==========================================

function setAvatarStatus(text) {
    if (avatarStatusText) {
        avatarStatusText.textContent = text;
    }
}

function setChatStatus(text) {
    if (chatStatus) {
        chatStatus.textContent = text;
    }
}

function setRecordingStatus(text) {
    if (recordingStatus) {
        recordingStatus.textContent = text;
    }
}

function updateMicrophoneButton() {
    if (!micButton) return;

    micButton.classList.toggle("recording", isRecording);

    micButton.disabled = isTranscribing || isChatBusy;

    if (micIcon) {
        micIcon.textContent = isRecording ? "⏹️" : "🎙️";
    }

    micButton.title = isRecording
        ? "Kaydı durdur"
        : "Sesli konuş";
}

// ==========================================
// PIPER AUDIO PLAYBACK
// ==========================================

function stopVoicePlayback() {
    if (currentAudio) {
        currentAudio.pause();
        currentAudio.currentTime = 0;

        currentAudio.onplay = null;
        currentAudio.onended = null;
        currentAudio.onerror = null;

        currentAudio = null;
    }

    stopSpeaking();

    speechAmplitude = 0;

    setAvatarStatus("IŞINOVA SİZİNLE");
}

function initializeAudioAnalyser(audio) {
    try {
        const AudioContextClass =
            window.AudioContext || window.webkitAudioContext;

        if (!AudioContextClass) {
            return false;
        }

        if (!audioContext) {
            audioContext = new AudioContextClass();
        }

        audioAnalyser = audioContext.createAnalyser();

        audioAnalyser.fftSize = 512;
        audioAnalyser.smoothingTimeConstant = 0.72;

        audioDataArray = new Uint8Array(
            audioAnalyser.fftSize
        );

        audioSourceNode =
            audioContext.createMediaElementSource(audio);

        audioSourceNode.connect(audioAnalyser);
        audioAnalyser.connect(audioContext.destination);

        return true;

    } catch (error) {
        console.warn("Audio analyser başlatılamadı:", error);

        audioAnalyser = null;
        audioDataArray = null;

        return false;
    }
}


async function speakText(text, audioData = {}) {
    if (isMuted) {
        stopVoicePlayback();
        return;
    }

    stopVoicePlayback();

    const audioUrl = audioData.audio_url;

    if (!audioUrl || !audioData.audio_available) {
        console.warn(
            "Piper ses dosyası bulunamadı:",
            audioData.audio_error
        );

        setAvatarStatus("SES ÜRETİLEMEDİ");
        return;
    }

    try {
        const absoluteAudioUrl = new URL(
            audioUrl,
            window.location.origin
        ).href;

        const audio = new Audio();

        audio.preload = "auto";
        currentAudio = audio;

        initializeAudioAnalyser(audio);

        audio.onplay = () => {
            if (currentAudio !== audio || isMuted) return;

            setAvatarStatus("IŞINOVA KONUŞUYOR");
            startSpeaking();
        };

        audio.onended = () => {
            if (currentAudio !== audio) return;

            currentAudio = null;

            stopSpeaking();

            speechAmplitude = 0;

            setAvatarStatus("IŞINOVA SİZİNLE");
        };

        audio.onerror = () => {
            if (currentAudio !== audio) return;

            console.error(
                "Piper ses dosyası oynatılamadı:",
                audio.error
            );

            currentAudio = null;

            stopSpeaking();

            setAvatarStatus("SES OYNATILAMADI");
        };

        audio.src = absoluteAudioUrl;

        if (audioContext?.state === "suspended") {
            await audioContext.resume();
        }

        if (isMuted) return;

        await audio.play();

    } catch (error) {
        console.error("Piper playback error:", error);

        if (currentAudio) {
            currentAudio.pause();
            currentAudio = null;
        }

        stopSpeaking();

        setAvatarStatus("SES OYNATILAMADI");
    }
}



async function requestSpeech(text) {
    if (isMuted || !text) return;

    try {
        const response = await fetch("/api/speech", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ text })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || "Ses üretilemedi."
            );
        }

        if (isMuted) return;

        await speakText(text, data);

    } catch (error) {
        console.error("PIPER REQUEST ERROR:", error);

        if (!isMuted) {
            setRecordingStatus(
                "Yanıt hazır, ancak ses oluşturulamadı."
            );

            setAvatarStatus("SES ÜRETİLEMEDİ");
        }
    }
}


// ==========================================
// MICROPHONE MIME TYPE
// ==========================================

function getSupportedRecordingMimeType() {
    if (!window.MediaRecorder) {
        return null;
    }

    const mimeTypes = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/ogg;codecs=opus",
        "audio/ogg"
    ];

    for (const mimeType of mimeTypes) {
        if (MediaRecorder.isTypeSupported(mimeType)) {
            return mimeType;
        }
    }

    return "";
}

// ==========================================
// MICROPHONE START
// ==========================================

async function startRecording() {
    if (isRecording || isTranscribing || isChatBusy) {
        return;
    }

    if (!navigator.mediaDevices?.getUserMedia) {
        setRecordingStatus(
            "Tarayıcınız mikrofon erişimini desteklemiyor."
        );
        return;
    }

    if (!window.MediaRecorder) {
        setRecordingStatus(
            "Tarayıcınız ses kaydını desteklemiyor."
        );
        return;
    }

    try {
        stopVoicePlayback();

        setRecordingStatus("Mikrofon erişimi bekleniyor...");
        setChatStatus("MİKROFON HAZIRLANIYOR");
        setAvatarStatus("SİZİ DİNLİYOR");

        microphoneStream = await navigator.mediaDevices.getUserMedia({
            audio: {
                echoCancellation: true,
                noiseSuppression: true,
                autoGainControl: true
            }
        });

        const mimeType = getSupportedRecordingMimeType();

        const recorderOptions = mimeType
            ? { mimeType }
            : {};

        mediaRecorder = new MediaRecorder(
            microphoneStream,
            recorderOptions
        );

        recordedChunks = [];

        mediaRecorder.ondataavailable = (event) => {
            if (event.data && event.data.size > 0) {
                recordedChunks.push(event.data);
            }
        };

        mediaRecorder.onerror = (event) => {
            console.error("MediaRecorder hatası:", event.error);

            setRecordingStatus("Ses kaydı sırasında hata oluştu.");

            cleanupMicrophone();
        };

        mediaRecorder.onstop = async () => {
            const actualMimeType =
                mediaRecorder?.mimeType ||
                mimeType ||
                "audio/webm";

            const audioBlob = new Blob(recordedChunks, {
                type: actualMimeType
            });

            cleanupMicrophone();

            if (!audioBlob.size) {
                setRecordingStatus("Ses kaydı boş.");
                setAvatarStatus("IŞINOVA SİZİNLE");
                return;
            }

            if (audioBlob.size > MAX_RECORDING_SIZE) {
                setRecordingStatus(
                    "Ses kaydı çok büyük. Daha kısa konuşmayı deneyin."
                );
                setAvatarStatus("IŞINOVA SİZİNLE");
                return;
            }

            await transcribeRecording(audioBlob);
        };

        mediaRecorder.start();

        isRecording = true;
        recordingStartedAt = Date.now();

        updateMicrophoneButton();

        setRecordingStatus(
            "🔴 Kayıt yapılıyor. Bitirmek için mikrofon düğmesine bas."
        );

        setChatStatus("SİZİ DİNLİYOR");
        setAvatarStatus("SİZİ DİNLİYOR");

    } catch (error) {
        console.error("Mikrofon başlatılamadı:", error);

        cleanupMicrophone();

        setRecordingStatus(
            error.name === "NotAllowedError"
                ? "Mikrofon izni verilmedi. Tarayıcı ayarlarından izin verin."
                : "Mikrofon başlatılamadı: " + error.message
        );

        setChatStatus("MİKROFON HATASI");
        setAvatarStatus("MİKROFON BEKLENİYOR");
    }
}

// ==========================================
// MICROPHONE STOP
// ==========================================

function stopRecording() {
    if (!mediaRecorder || !isRecording) {
        return;
    }

    isRecording = false;

    updateMicrophoneButton();

    const durationSeconds = Math.floor(
        (Date.now() - recordingStartedAt) / 1000
    );

    setRecordingStatus(
        `Kayıt tamamlandı (${durationSeconds} sn). Ses yazıya çevriliyor...`
    );

    setChatStatus("SES ÇÖZÜMLENİYOR");
    setAvatarStatus("KONUŞMANIZ ÇÖZÜMLENİYOR");

    if (mediaRecorder.state !== "inactive") {
        mediaRecorder.stop();
    }
}

// ==========================================
// MICROPHONE CLEANUP
// ==========================================

function cleanupMicrophone() {
    if (microphoneStream) {
        microphoneStream.getTracks().forEach((track) => {
            track.stop();
        });

        microphoneStream = null;
    }

    mediaRecorder = null;
    isRecording = false;

    updateMicrophoneButton();
}

// ==========================================
// LOCAL WHISPER TRANSCRIPTION
// ==========================================

async function transcribeRecording(audioBlob) {
    if (isTranscribing) return;

    isTranscribing = true;

    updateMicrophoneButton();

    setRecordingStatus("Işınova konuşmanızı yazıya çeviriyor...");
    setChatStatus("KONUŞMA METNE ÇEVRİLİYOR");
    setAvatarStatus("KONUŞMANIZI ANLIYORUM");

    try {
        const formData = new FormData();

        const fileName = audioBlob.type.includes("ogg")
            ? "recording.ogg"
            : "recording.webm";

        formData.append("file", audioBlob, fileName);

        const response = await fetch("/api/transcribe", {
            method: "POST",
            body: formData
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || "Ses yazıya çevrilemedi."
            );
        }

        const recognizedText = (data.text || "").trim();

        if (!recognizedText) {
            setRecordingStatus(
                "Konuşma algılanamadı. Biraz daha net konuşmayı deneyin."
            );

            setChatStatus("KONUŞMA ALGILANAMADI");
            setAvatarStatus("IŞINOVA SİZİNLE");

            return;
        }

        console.log("Whisper sonucu:", recognizedText);

        setRecordingStatus(
            "Algılanan konuşma: " + recognizedText
        );

        // Tanınan metni sohbet alanına yaz.
        if (messageInput) {
            messageInput.value = recognizedText;
        }

        // Tanınan metni doğrudan AI sistemine gönder.
        await sendMessage(recognizedText);

    } catch (error) {
        console.error("STT ERROR:", error);

        setRecordingStatus(
            "Ses çözümlenemedi: " + error.message
        );

        setChatStatus("SES ÇÖZÜMLEME HATASI");
        setAvatarStatus("IŞINOVA SİZİNLE");

    } finally {
        isTranscribing = false;

        updateMicrophoneButton();
    }
}

// ==========================================
// MICROPHONE BUTTON EVENT
// ==========================================

if (micButton) {
    micButton.addEventListener("click", async () => {
        if (isRecording) {
            stopRecording();
        } else {
            await startRecording();
        }
    });

    updateMicrophoneButton();
}

// ==========================================
// SCENE INITIALIZATION
// ==========================================

function initializeScene() {
    if (!avatarCanvas || !avatarStage) {
        console.error("Hologram canvas bulunamadı.");
        return;
    }

    scene = new THREE.Scene();

    clock = new THREE.Clock();

    camera = new THREE.PerspectiveCamera(
        30,
        avatarStage.clientWidth / avatarStage.clientHeight,
        0.1,
        100
    );

    camera.position.set(0, 1.4, 1.15);
    camera.lookAt(0, 1.4, 0);

    renderer = new THREE.WebGLRenderer({
        canvas: avatarCanvas,
        alpha: true,
        antialias: true,
        powerPreference: "high-performance"
    });

    renderer.setPixelRatio(
        Math.min(window.devicePixelRatio, 1.5)
    );

    renderer.setSize(
        avatarStage.clientWidth,
        avatarStage.clientHeight,
        false
    );

    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.2;

    const ambientLight = new THREE.HemisphereLight(
        0xb9faff,
        0x10243b,
        2
    );

    scene.add(ambientLight);

    const frontLight = new THREE.DirectionalLight(
        0xffffff,
        2.2
    );

    frontLight.position.set(0, 2, 4);
    scene.add(frontLight);

    const cyanLight = new THREE.PointLight(
        0x22d3c5,
        18,
        8
    );

    cyanLight.position.set(-2, 1.5, 2);
    scene.add(cyanLight);

    const blueLight = new THREE.PointLight(
        0x277bff,
        12,
        8
    );

    blueLight.position.set(2, 1.5, -1);
    scene.add(blueLight);

    createParticles();

    window.addEventListener("resize", resizeScene);

    avatarStage.addEventListener("pointermove", (event) => {
        const rect = avatarStage.getBoundingClientRect();

        pointer.x = (
            (event.clientX - rect.left) / rect.width
        ) * 2 - 1;

        pointer.y = -(
            (event.clientY - rect.top) / rect.height
        ) * 2 + 1;
    });

    avatarStage.addEventListener("pointerleave", () => {
        pointer.set(0, 0);
    });

    animate();
}

// ==========================================
// HOLOGRAM PARTICLES
// ==========================================

function createParticles() {
    const particleCount = 350;

    const positions = new Float32Array(
        particleCount * 3
    );

    for (let i = 0; i < particleCount; i++) {
        positions[i * 3] = (Math.random() - 0.5) * 5;
        positions[i * 3 + 1] = Math.random() * 3;
        positions[i * 3 + 2] = -Math.random() * 2;
    }

    const geometry = new THREE.BufferGeometry();

    geometry.setAttribute(
        "position",
        new THREE.BufferAttribute(positions, 3)
    );

    const material = new THREE.PointsMaterial({
        color: 0x4ceee2,
        size: 0.018,
        transparent: true,
        opacity: 0.65,
        depthWrite: false
    });

    const particles = new THREE.Points(
        geometry,
        material
    );

    scene.add(particles);
}

// ==========================================
// VRM MODEL LOADER
// ==========================================

async function loadVRM() {
    const loader = new GLTFLoader();

    loader.register((parser) => {
        return new VRMLoaderPlugin(parser);
    });

    try {
        setAvatarStatus("DİJİTAL KARAKTER YÜKLENİYOR");

        const gltf = await loader.loadAsync(
            "/static/models/isinova.vrm"
        );

        const vrm = gltf.userData.vrm;

        if (!vrm) {
            throw new Error("Dosyada VRM karakteri bulunamadı.");
        }

        currentVRM = vrm;

        scene.add(vrm.scene);

        vrm.scene.position.set(0, 0, 0);
        vrm.scene.rotation.set(0, Math.PI, 0);

        const humanoid = vrm.humanoid;

        const leftUpperArm =
            humanoid.getNormalizedBoneNode("leftUpperArm");

        const rightUpperArm =
            humanoid.getNormalizedBoneNode("rightUpperArm");

        const leftLowerArm =
            humanoid.getNormalizedBoneNode("leftLowerArm");

        const rightLowerArm =
            humanoid.getNormalizedBoneNode("rightLowerArm");

        if (leftUpperArm) {
            leftUpperArm.rotation.z = 1.25;
            leftUpperArm.rotation.x = 0.05;
        }

        if (rightUpperArm) {
            rightUpperArm.rotation.z = -1.25;
            rightUpperArm.rotation.x = 0.05;
        }

        if (leftLowerArm) {
            leftLowerArm.rotation.y = -0.15;
        }

        if (rightLowerArm) {
            rightLowerArm.rotation.y = 0.15;
        }

        headBone = vrm.humanoid.getNormalizedBoneNode("head");

        vrm.scene.updateMatrixWorld(true);

        const headPosition = new THREE.Vector3();

        if (headBone) {
            headBone.getWorldPosition(headPosition);
        } else {
            headPosition.set(0, 1.4, 0);
        }

        const lookTarget = headPosition.clone();

        lookTarget.y -= 0.04;

        camera.position.set(
            lookTarget.x,
            lookTarget.y,
            lookTarget.z + 1.15
        );

        camera.lookAt(lookTarget);
        camera.updateProjectionMatrix();

        if (avatarLoading) {
            avatarLoading.classList.add("hidden");
        }

        setAvatarStatus("IŞINOVA SİZİNLE");

        console.log("IŞINOVA AI VRM MODEL READY", vrm);

    } catch (error) {
        console.error("VRM MODEL ERROR:", error);

        setAvatarStatus("MODEL BEKLENİYOR");

        if (avatarLoading) {
            const loadingText =
                avatarLoading.querySelector("span");

            if (loadingText) {
                loadingText.textContent =
                    "VRM modeli bulunamadı. Model dosyasını kontrol edin.";
            }
        }
    }
}

// ==========================================
// SPEAKING CONTROL
// ==========================================

function startSpeaking() {
    isSpeaking = true;
    speechTimer = 0;
}

function stopSpeaking() {
    isSpeaking = false;
    speechAmplitude = 0;
}

// ==========================================
// AUDIO AMPLITUDE ANALYSIS
// ==========================================

function updateAudioAmplitude() {
    if (
        !isSpeaking ||
        !audioAnalyser ||
        !audioDataArray
    ) {
        speechAmplitude = THREE.MathUtils.lerp(
            speechAmplitude,
            0,
            0.15
        );

        return;
    }

    audioAnalyser.getByteTimeDomainData(audioDataArray);

    let sum = 0;

    for (let i = 0; i < audioDataArray.length; i++) {
        const sample = (audioDataArray[i] - 128) / 128;
        sum += sample * sample;
    }

    const rms = Math.sqrt(sum / audioDataArray.length);

    const targetAmplitude = THREE.MathUtils.clamp(
        rms * 5.5,
        0,
        1
    );

    speechAmplitude = THREE.MathUtils.lerp(
        speechAmplitude,
        targetAmplitude,
        0.45
    );
}

// ==========================================
// MOUTH & EXPRESSION ANIMATION
// ==========================================

function updateMouthAnimation(delta, elapsed) {
    const expressionManager = currentVRM?.expressionManager;

    if (!expressionManager) {
        return;
    }

    updateAudioAmplitude();

    if (isSpeaking) {
        const openness = THREE.MathUtils.clamp(
            speechAmplitude * 1.5,
            0.04,
            0.85
        );

        expressionManager.setValue("aa", openness);

        expressionManager.setValue(
            "oh",
            openness * (
                0.15 + Math.abs(Math.sin(elapsed * 5)) * 0.18
            )
        );

        expressionManager.setValue(
            "ee",
            openness * (
                0.08 + Math.abs(Math.sin(elapsed * 8)) * 0.12
            )
        );

        expressionManager.setValue("ih", 0);
        expressionManager.setValue("ou", 0);

        const prevHappy =
            expressionManager.getValue("happy") ?? 0;

        expressionManager.setValue(
            "happy",
            THREE.MathUtils.lerp(
                prevHappy,
                0.18,
                delta * 8
            )
        );

    } else {
        for (const vowel of mouthVowels) {
            const previous =
                expressionManager.getValue(vowel) ?? 0;

            expressionManager.setValue(
                vowel,
                THREE.MathUtils.lerp(
                    previous,
                    0,
                    delta * 14
                )
            );
        }

        const prevHappy =
            expressionManager.getValue("happy") ?? 0;

        expressionManager.setValue(
            "happy",
            THREE.MathUtils.lerp(
                prevHappy,
                0.05,
                delta * 5
            )
        );
    }
}

// ==========================================
// AVATAR ANIMATION
// ==========================================

function animateAvatar(delta, elapsed) {
    if (!currentVRM) {
        return;
    }

    if (headBone) {
        const idleY = Math.sin(elapsed * 0.55) * 0.025;
        const idleX = Math.sin(elapsed * 0.35) * 0.012;

        const speakNodX = isSpeaking
            ? Math.sin(elapsed * 9) * 0.025
            : 0;

        const speakTiltZ = isSpeaking
            ? Math.cos(elapsed * 5.5) * 0.02
            : 0;

        const targetY = pointer.x * 0.16 + idleY;

        const targetX =
            -pointer.y * 0.08 + idleX + speakNodX;

        headBone.rotation.y = THREE.MathUtils.lerp(
            headBone.rotation.y,
            targetY,
            delta * 2.5
        );

        headBone.rotation.x = THREE.MathUtils.lerp(
            headBone.rotation.x,
            targetX,
            delta * 2.5
        );

        headBone.rotation.z = THREE.MathUtils.lerp(
            headBone.rotation.z,
            speakTiltZ,
            delta * 3
        );
    }

    updateMouthAnimation(delta, elapsed);

    const expressionManager = currentVRM.expressionManager;

    if (expressionManager) {
        blinkTimer -= delta;

        if (blinkTimer <= 0 && blinkDuration <= 0) {
            blinkDuration = 0.16;
        }

        if (blinkDuration > 0) {
            blinkDuration -= delta;

            const progress = Math.max(
                0,
                1 - blinkDuration / 0.16
            );

            const blinkValue = Math.sin(progress * Math.PI);

            expressionManager.setValue(
                "blink",
                blinkValue
            );

            if (blinkDuration <= 0) {
                expressionManager.setValue("blink", 0);
                blinkTimer = 2.5 + Math.random() * 3;
            }
        }
    }

    currentVRM.update(delta);
}

// ==========================================
// RENDER LOOP
// ==========================================

function animate() {
    requestAnimationFrame(animate);

    if (!renderer || !scene || !camera) {
        return;
    }

    const delta = Math.min(clock.getDelta(), 0.05);
    const elapsed = clock.elapsedTime;

    animateAvatar(delta, elapsed);

    renderer.render(scene, camera);
}

// ==========================================
// RESIZE
// ==========================================

function resizeScene() {
    if (!renderer || !camera || !avatarStage) {
        return;
    }

    const width = avatarStage.clientWidth;
    const height = avatarStage.clientHeight;

    if (!width || !height) {
        return;
    }

    camera.aspect = width / height;
    camera.updateProjectionMatrix();

    renderer.setSize(width, height, false);

    renderer.setPixelRatio(
        Math.min(window.devicePixelRatio, 1.5)
    );
}

// ==========================================
// CHAT SYSTEM
// ==========================================


async function sendMessage(message) {
    message = (message || "").trim();

    if (!message || isChatBusy) {
        return;
    }

    isChatBusy = true;

    stopVoicePlayback();

    addMessage(message, "user-message");

    if (messageInput) {
        messageInput.value = "";
    }

    if (sendButton) {
        sendButton.disabled = true;
    }

    updateMicrophoneButton();

    const loading = addMessage(
        "Işınova düşünüyor...",
        "ai-message"
    );

    setChatStatus("IŞINOVA DÜŞÜNÜYOR");
    setAvatarStatus("SİZİ ANLIYORUM");

    try {
        const response = await fetch("/api/chat", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                message,
                user_id: userId,
                session_id: sessionId
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.detail || "AI yanıt veremedi."
            );
        }

        userId = data.user_id;
        sessionId = data.session_id;

        localStorage.setItem(
            "isinova_user_id",
            userId
        );

        localStorage.setItem(
            "isinova_session_id",
            sessionId
        );

        // AI metnini hemen göster.
        loading.textContent = data.reply;

        setChatStatus("YANIT HAZIR");

        // Piper sesini ayrı istekte üret.
        if (!isMuted) {
            setAvatarStatus("SES HAZIRLANIYOR");

            // Bilerek await kullanılmıyor.
            // Böylece sohbet arayüzü ses üretimini beklemiyor.
            requestSpeech(data.reply);

        } else {
            setAvatarStatus("IŞINOVA SİZİNLE");
        }

    } catch (error) {
        console.error("CHAT ERROR:", error);

        stopVoicePlayback();

        loading.textContent =
            "Bağlantı hatası: " + error.message;

        setAvatarStatus("BAĞLANTI KONTROL EDİLİYOR");
        setChatStatus("BAĞLANTI HATASI");

    } finally {
        isChatBusy = false;

        if (sendButton) {
            sendButton.disabled = false;
        }

        updateMicrophoneButton();

        if (messageInput) {
            messageInput.focus();
        }
    }
}


// ==========================================
// CHAT FORM EVENT
// ==========================================

if (chatForm) {
    chatForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        if (isRecording) {
            setRecordingStatus(
                "Önce mikrofon kaydını durdurmalısın."
            );
            return;
        }

        const message = messageInput?.value?.trim();

        if (!message) return;

        await sendMessage(message);
    });
}

// ==========================================
// ADD CHAT MESSAGE
// ==========================================

function addMessage(text, className) {
    if (!chatMessages) {
        console.warn("Sohbet alanı bulunamadı:", text);
        return document.createElement("div");
    }

    const message = document.createElement("div");

    message.className = `message ${className}`;
    message.textContent = text;

    chatMessages.appendChild(message);

    chatMessages.scrollTop =
        chatMessages.scrollHeight;

    return message;
}

// ==========================================
// APPLICATION START
// ==========================================

initializeScene();
loadVRM();

// Sayfa kapanırken mikrofonu kapat.
window.addEventListener("beforeunload", () => {
    if (microphoneStream) {
        microphoneStream.getTracks().forEach((track) => {
            track.stop();
        });
    }
});
