// Same rules as helpdesk/schemas.py; the server checks them again.

export const SUBJECT_ERROR = 'Subject must be between 3 and 120 characters';
export const EMAIL_ERROR = 'Enter a valid email address';
export const FILE_TOO_LARGE = 'File is too large (max 5 MB)';
export const MAX_FILE_BYTES = 5 * 1024 * 1024;

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s.]+$/;

export const subjectError = (value: string) => {
  const n = value.trim().length;
  return n >= 3 && n <= 120 ? null : SUBJECT_ERROR;
};

export const emailError = (value: string) => (EMAIL_RE.test(value.trim()) ? null : EMAIL_ERROR);
