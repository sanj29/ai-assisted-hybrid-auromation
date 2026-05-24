# ──────────────────────────────────────────────────────────────────────────────
# QA automation entrypoints.
#
# Common workflows:
#   make build-ios   → rebuild the iOS .app from latest source in DerivedData
#   make test-ios    → rebuild + run the iOS pipeline (Tasks 3 & 4)
#   make build-android  → build app-debug.apk
#   make test-android   → rebuild + run the Android pipeline
# ──────────────────────────────────────────────────────────────────────────────

APP_DIR     := /Users/sanjay.singh/personal/ai-sdlc-patient-portal/mobile/ai-sdlc-patient-portal/mobile
IOS_DEVICE  ?= iPhone 16 Pro
ANDROID_PKG ?= com.anonymous.mobile
ANDROID_ACT ?= .MainActivity
ANDROID_VER ?= 16

.PHONY: build-ios test-ios build-android test-android clean-derived

# ── iOS ───────────────────────────────────────────────────────────────────────
# RCT_NEW_ARCH_ENABLED=1 is required because the app's reanimated version
# refuses to build under the legacy architecture (app.json sets newArchEnabled:
# false, but Expo Go ignores it; standalone builds need this override).
build-ios:
	@echo "→ Pulling latest source"
	cd $(APP_DIR) && git pull --ff-only || true
	@echo "→ Installing JS deps"
	cd $(APP_DIR) && npm install --silent
	@echo "→ Expo prebuild (idempotent)"
	cd $(APP_DIR) && RCT_NEW_ARCH_ENABLED=1 npx expo prebuild --platform ios --no-install
	@echo "→ Installing iOS Pods"
	cd $(APP_DIR)/ios && RCT_NEW_ARCH_ENABLED=1 pod install
	@echo "→ Building & installing on simulator"
	cd $(APP_DIR) && RCT_NEW_ARCH_ENABLED=1 npx expo run:ios --no-install --no-bundler --device "$(IOS_DEVICE)"
	@echo "→ iOS build complete"

test-ios: build-ios
	python3 run_pipeline.py --project SCRUM --mobile --platform ios --from-task 3

# ── Android ───────────────────────────────────────────────────────────────────
build-android:
	@echo "→ Pulling latest source"
	cd $(APP_DIR) && git pull --ff-only || true
	@echo "→ Installing JS deps"
	cd $(APP_DIR) && npm install --silent
	@echo "→ Expo prebuild (idempotent)"
	cd $(APP_DIR) && npx expo prebuild --platform android --no-install
	@echo "→ Building & installing app-debug.apk"
	cd $(APP_DIR)/android && ./gradlew :app:assembleDebug :app:installDebug
	@echo "→ Android build complete"

test-android: build-android
	ANDROID_APP_PACKAGE=$(ANDROID_PKG) \
	ANDROID_APP_ACTIVITY=$(ANDROID_ACT) \
	ANDROID_PLATFORM_VERSION=$(ANDROID_VER) \
	ANDROID_DEVICE_NAME=emulator-5554 \
	python3 run_pipeline.py --project SCRUM --mobile --platform android --from-task 3

# ── Maintenance ───────────────────────────────────────────────────────────────
clean-derived:
	rm -rf $$HOME/Library/Developer/Xcode/DerivedData/mobile-*
