// MIT, Honorlock 1.5.2. Diagnostic patch: disable reload and global assignment.
// src/interfaces/window-message.ts
function e(e) {
	return {
		message: "platformInit",
		pageHasExtensionInstallIframe: e
	};
}
function t(e) {
	let t = e.session.configurations.exam_toggles;
	return {
		alerts: e.session.alerts ?? [],
		message: "sessionSetup",
		app_url: e.app_url,
		student: e.session.session,
		exam_toggles: n(t),
		translations: e.session.configurations.translations,
		shortcut_detection_enabled: e.session.configurations.shortcut_detection_enabled,
		simulated: e.session.configurations.simulated,
		guidelines: {
			allowed_messages: e.session.configurations.guidelines.allowed_messages,
			not_allowed_messages: e.session.configurations.guidelines.not_allowed_messages
		},
		whitelisted_urls: e.session.configurations.whitelisted_urls,
		additional_instructions: e.session.configurations.additional_instructions,
		camera_url: e.session.camera_url,
		external_exam_id: e.external_exam_id,
		exam_taker_id: e.exam_taker_id,
		exam_taker_name: e.exam_taker_name,
		exam_taker_attempt_id: e.exam_taker_attempt_id,
		additionally_supported_url: e.additionally_supported_url
	};
}
function n(e) {
	let t = {};
	return e.forEach((e) => {
		t[e.id] = e;
	}), t;
}
function r(e, t) {
	return {
		message: "launchCamera",
		session_id: e,
		camera_url: t
	};
}
function i(e, t, n) {
	return {
		message: "questionLoaded",
		question: {
			number: e,
			text: t,
			html: n
		}
	};
}
function a(e) {
	return {
		message: "clearExamBrowserHistory",
		startTime: e
	};
}
var o = { message: "examSubmit" }, s = { message: "examLoaded" }, c = { message: "examClosed" }, l = class {
	callbacks;
	protectedCallbacks;
	constructor() {
		this.callbacks = /* @__PURE__ */ new Map(), this.protectedCallbacks = /* @__PURE__ */ new Map();
	}
	reset() {
		this.callbacks = /* @__PURE__ */ new Map(), this.protectedCallbacks = /* @__PURE__ */ new Map();
	}
	put(e, t, n = !1, r = !1) {
		if (n && this.clear(e), this.callbacks.has(e) || (this.callbacks.set(e, []), this.protectedCallbacks.set(e, [])), r) {
			let n = this.protectedCallbacks.get(e);
			n?.push(t.toString()), this.protectedCallbacks.set(e, n);
		}
		let i = this.callbacks.get(e);
		i?.push(t), this.callbacks.set(e, i);
	}
	get(e) {
		return this.callbacks.get(e);
	}
	has(e) {
		let t = this.callbacks.get(e);
		return t !== void 0 && t.length > 0;
	}
	clear(e) {
		let t = this.protectedCallbacks.get(e);
		if (t === void 0 || t?.length === 0) {
			this.callbacks.set(e, []);
			return;
		}
		let n = this.callbacks.get(e);
		n?.forEach((e, r) => {
			t?.includes(e.toString()) || n.splice(r, 1);
		}), this.callbacks.set(e, n);
	}
	run(e) {
		this.callbacks.get(e.data.message)?.forEach((t) => t(e.data));
	}
	runForEventName(e, t) {
		this.callbacks.get(e)?.forEach((e) => e(t));
	}
}, u = class {
	allowedCallbackEvents = [
		"honorlock:instructions:launchProctoring",
		"honorlock:extension:installedSuccessfully",
		"honorlock:extension:sessionSetupSuccess",
		"honorlock:extension:sessionSetupError",
		"honorlock:extension:beginExam",
		"honorlock:instructions:resized",
		"honorlock:extension:contentScriptInjected",
		"honorlock:extension:removed",
		"honorlock:extension:offline",
		"honorlock:extension:installed",
		"honorlock:exam:loaded"
	];
	callbackCollection;
	sessionConfig;
	sessionSetupError = !1;
	listeningForMessages = !1;
	initialized;
	constructor() {
		this.callbackCollection = new l(), this.initialized = !1, this.setupDefaultCallbacks();
	}
	get isInitialized() {
		return this.initialized;
	}
	get isListeningForMessages() {
		return this.listeningForMessages;
	}
	async init() {
		if (this.isInitialized) return;
		this.setupListeners(), window.postMessage(e(this.pageHasExtensionInstallIframe()), window.origin);
		let t = /* @__PURE__ */ new Date();
		return new Promise((e, n) => {
			let r = () => {
				if ((/* @__PURE__ */ new Date()).getTime() - t.getTime() > 1e4) return n("platformInit timed out");
				if (this.initialized) return e();
				setTimeout(r, 100);
			};
			r();
		});
	}
	async setupSession(e) {
		if (this.sessionConfig) throw "Session has already been setup!";
		window.postMessage(t(e), window.origin), this.callbackCollection.put("honorlock:extension:sessionSetupSuccess", () => {
			this.sessionConfig = e, this.callbackCollection.put("honorlock:instructions:launchProctoring", () => {
				window.postMessage(r(e.session.session.uuid, e.session.camera_url), window.origin);
			}, !0);
		}, !0), this.callbackCollection.put("honorlock:extension:sessionSetupError", () => {
			this.sessionSetupError = !0;
		}, !0);
		let n = /* @__PURE__ */ new Date();
		return new Promise((e, t) => {
			let r = () => {
				if ((/* @__PURE__ */ new Date()).getTime() - n.getTime() > 1e4 || this.sessionSetupError) return t("Session setup failed!");
				if (this.sessionConfig) return e();
				setTimeout(r, 100);
			};
			r();
		});
	}
	onLaunchProctoringIframeResize(e) {
		this.callbackCollection.put("honorlock:instructions:resized", e);
	}
	onExtensionVerified(e) {
		this.callbackCollection.put("honorlock:extension:installedSuccessfully", e);
	}
	onBeginExam(e) {
		this.callbackCollection.put("honorlock:extension:beginExam", e);
	}
	onExtensionRemoved(e) {
		this.callbackCollection.put("honorlock:extension:removed", e);
	}
	onExtensionOffline(e) {
		this.callbackCollection.put("honorlock:extension:offline", e);
	}
	onExamSubmit(e) {
		if (this.callbackCollection.has("honorlock:exam:submit")) throw "An onExamSubmit callback has already been registered. Only 1 onExamSubmit callback is supported.";
		this.callbackCollection.put("honorlock:exam:submit", e, !1, !0);
	}
	examClosed() {
		window.postMessage(c, window.origin), this.reset();
	}
	examSubmit() {
		if (!this.callbackCollection.has("honorlock:exam:submit")) throw "No exam submit callback!";
		window.postMessage(o, window.origin), this.callbackCollection.runForEventName("honorlock:exam:submit"), this.reset();
	}
	pageHasExtensionInstallIframe() {
		let e = Array.from(document.getElementsByTagName("iframe")), t = /* @__PURE__ */ new RegExp(/^(?:[^.]+\.)*honorlock\.com(\/.*)?\/install\/extension(\?.*)?$/);
		return !e.every((e) => !t.test(e.src));
	}
	questionLoaded(e, t, n) {
		window.postMessage(i(e, t, n), window.origin);
	}
	onExamLoaded(e) {
		this.callbackCollection.put("honorlock:exam:loaded", e, !1, !0);
	}
	examLoaded(e = null) {
		window.postMessage(s, window.origin), e !== null && window.postMessage(a(e), window.origin);
	}
	handleMessageListeners = (e) => {
		this.allowedCallbackEvents.includes(e.data.message) && this.runCallbacks(e);
	};
	setupListeners() {
		this.listeningForMessages ||= (window.addEventListener("message", this.handleMessageListeners), !0);
	}
	reset() {
		window.removeEventListener("message", this.handleMessageListeners), this.listeningForMessages = !1, this.callbackCollection.reset(), this.sessionConfig = void 0, this.sessionSetupError = !1, this.initialized = !1, this.setupDefaultCallbacks();
	}
	runCallbacks(e) {
		this.callbackCollection.run(e);
	}
	setupDefaultCallbacks() {
		this.callbackCollection.put("honorlock:extension:contentScriptInjected", () => {
			this.initialized = !0;
		}), this.callbackCollection.put("honorlock:extension:installed", () => {
			/* Diagnostic build: never reload an exam page. */
		});
	}
};
/* Diagnostic build: do not replace an existing global SDK instance. */
export { u as Honorlock };
