import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, NavLink, Route, Routes } from 'react-router';
import { ApiError, getStatus } from './api';
import './style.css';
function Home() {
 const [health,setHealth]=useState('检查中'); const [ready,setReady]=useState('检查中');
 useEffect(()=>{const controller=new AbortController(); const update=(path:'/api/health'|'/api/ready',set:(s:string)=>void)=>{getStatus(path,controller.signal).then(set).catch((e:unknown)=>{if (!controller.signal.aborted) set(e instanceof ApiError ? (e.kind==='http' ? `服务返回 ${e.status}` : e.kind==='network' ? '无法连接' : '响应无效') : '检查失败');});}; update('/api/health',setHealth);update('/api/ready',setReady);return ()=>controller.abort();},[]);
 return <section><h1>影像研究工作台</h1><p>应用基础服务状态</p><div className="card"><h2>服务连接</h2><p>进程存活：{health}</p><p>数据库就绪：{ready}</p><small>仅供研究与学习，不构成临床诊断。</small></div></section>;
}
function App(){return <div className="shell"><header><b>Medical Vision</b><span>影像研究工作台</span></header><aside><NavLink to="/" end>影像工作台</NavLink></aside><main><Routes><Route path="/" element={<Home/>}/><Route path="*" element={<section><h1>页面不存在</h1><NavLink to="/">返回工作台</NavLink></section>}/></Routes></main></div>}
const root=document.getElementById('root');if(!root) throw new Error('Missing root');createRoot(root).render(<BrowserRouter><App/></BrowserRouter>);
