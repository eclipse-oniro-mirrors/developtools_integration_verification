/*
 * Copyright (c) 2026 Shenzhen Kaihong Digital Industry Development Co., Ltd.
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */
#include "napi/native_api.h"
#include <cstdlib>
#include <csignal>
#include <unistd.h>

static constexpr int kCrashWriteValue = 42;

static void CrashSegvNullptr()
{
    volatile int *p = nullptr;
    *p = kCrashWriteValue;
}

static napi_value TriggerSegv(napi_env env, napi_callback_info info)
{
    (void)env;
    (void)info;
    CrashSegvNullptr();
    return nullptr;
}

static napi_value TriggerAbort(napi_env env, napi_callback_info info)
{
    (void)env;
    (void)info;
    raise(SIGABRT);
    return nullptr;
}

static volatile sig_atomic_t g_reentryGuard = 0;

static void SegvReentryHandler(int signo)
{
    (void)signo;
    if (g_reentryGuard != 0) {
        return;
    }
    g_reentryGuard = 1;
    CrashSegvNullptr();
}

static napi_value TriggerSegvReentrant(napi_env env, napi_callback_info info)
{
    (void)env;
    (void)info;
    g_reentryGuard = 0;
    struct sigaction sa {};
    sa.sa_handler = SegvReentryHandler;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = SA_NODEFER;
    sigaction(SIGSEGV, &sa, nullptr);
    raise(SIGSEGV);
    return nullptr;
}

static napi_value ThrowTypeError(napi_env env, napi_callback_info info)
{
    (void)info;
    napi_throw_type_error(env, nullptr, "napi type error");
    return nullptr;
}

EXTERN_C_START
static napi_value Init(napi_env env, napi_value exports)
{
    napi_property_descriptor desc[] = {
        { "triggerSegv", nullptr, TriggerSegv, nullptr, nullptr, nullptr, napi_default, nullptr },
        { "triggerSegvReentrant", nullptr, TriggerSegvReentrant, nullptr, nullptr, nullptr, napi_default, nullptr },
        { "triggerAbort", nullptr, TriggerAbort, nullptr, nullptr, nullptr, napi_default, nullptr },
        { "throwTypeError", nullptr, ThrowTypeError, nullptr, nullptr, nullptr, napi_default, nullptr },
    };
    napi_define_properties(env, exports, sizeof(desc) / sizeof(desc[0]), desc);
    return exports;
}
EXTERN_C_END

static napi_module demoModule = {
    .nm_version = 1,
    .nm_flags = 0,
    .nm_filename = nullptr,
    .nm_register_func = Init,
    .nm_modname = "entry",
    .nm_priv = ((void *)0),
    .reserved = { 0 },
};

extern "C" __attribute__((constructor)) void RegisterEntryModule(void)
{
    napi_module_register(&demoModule);
}
