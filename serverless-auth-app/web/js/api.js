// 自分たちの API（CloudFront の /api/*）を呼ぶ。アクセストークンを Authorization ヘッダーに付ける。
import { getAccessToken } from './auth.js';

let apiBase = '/api';

export function init(config) {
  apiBase = config.apiBase || '/api';
}

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function request(method, path, body) {
  const token = await getAccessToken();
  const headers = { Accept: 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const res = await fetch(`${apiBase}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  let data = null;
  try {
    data = await res.json();
  } catch (e) {
    data = null; // JSON ではない応答（WAF や CloudFront が返したエラーページなど）
  }
  if (!res.ok) {
    const message = data && data.message ? data.message : 'JSON ではない応答です。WAF や CloudFront が返したのかもしれません';
    throw new ApiError(res.status, message);
  }
  return data || {};
}

export const api = {
  me: () => request('GET', '/me'),
  myBoards: () => request('GET', '/boards'),
  createBoard: (name, description) => request('POST', '/boards', { name, description }),
  board: (boardId) => request('GET', `/boards/${boardId}`),
  invite: (boardId, email, role) => request('POST', `/boards/${boardId}/members`, { email, role }),
  removeMember: (boardId, userId) => request('DELETE', `/boards/${boardId}/members/${userId}`),
  posts: (boardId) => request('GET', `/boards/${boardId}/posts`),
  createPost: (boardId, title, body) => request('POST', `/boards/${boardId}/posts`, { title, body }),
  updatePost: (boardId, postId, title, body) => request('PUT', `/boards/${boardId}/posts/${postId}`, { title, body }),
  deletePost: (boardId, postId) => request('DELETE', `/boards/${boardId}/posts/${postId}`),
  comments: (boardId, postId) => request('GET', `/boards/${boardId}/posts/${postId}/comments`),
  createComment: (boardId, postId, body) => request('POST', `/boards/${boardId}/posts/${postId}/comments`, { body }),
  tasks: (boardId) => request('GET', `/boards/${boardId}/tasks`),
  createTask: (boardId, task) => request('POST', `/boards/${boardId}/tasks`, task),
  updateTask: (boardId, taskId, changes) => request('PUT', `/boards/${boardId}/tasks/${taskId}`, changes),
  myTasks: () => request('GET', '/my/tasks'),
  allBoards: () => request('GET', '/admin/boards'),
};
