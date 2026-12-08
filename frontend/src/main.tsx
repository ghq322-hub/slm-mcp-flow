// Copyright 2026 slm-mcp-flow contributors
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// See the LICENSE file in the project root for license information.

import React from "react";
import ReactDOM from "react-dom/client";
import { App as AntApp, ConfigProvider } from "antd";
import zhCN from "antd/locale/zh_CN";
import "antd/dist/reset.css";
import App from "./App";

// 组件库：Ant Design v6（React 18）。
// reset.css 必须显式引入：antd 组件的样式是 CSS-in-JS，但浏览器默认样式（margin、
// 字体、box-sizing）仍要这一份基线，否则会"有组件、没排版"。
ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ConfigProvider
      locale={zhCN}
      // 关掉"两个汉字之间自动插空格"，否则「开始」会显示成「开 始」
      button={{ autoInsertSpace: false }}
      theme={{
        token: {
          colorPrimary: "#2563eb",
          borderRadius: 8,
          fontSize: 14,
        },
      }}
    >
      {/* AntApp 提供 message/modal 上下文，页面里用 App.useApp() 取 */}
      <AntApp>
        <App />
      </AntApp>
    </ConfigProvider>
  </React.StrictMode>
);