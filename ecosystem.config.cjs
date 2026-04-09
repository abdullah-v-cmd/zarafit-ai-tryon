module.exports = {
  apps: [
    {
      name: 'zarafit',
      script: 'python3',
      args: '-m uvicorn main:app --host 0.0.0.0 --port 3000 --workers 1',
      cwd: '/home/user/webapp',
      watch: false,
      instances: 1,
      exec_mode: 'fork',
      env: {
        PYTHONPATH: '/home/user/webapp',
        PYTHONUNBUFFERED: '1'
      },
      max_memory_restart: '800M',
      error_file: '/home/user/webapp/logs/error.log',
      out_file: '/home/user/webapp/logs/out.log',
      log_date_format: 'YYYY-MM-DD HH:mm:ss'
    }
  ]
}
