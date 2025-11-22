# Git Push Checklist

## ✅ Pre-Push Security Checklist

Before pushing your code to Git, verify the following:

### 1. Environment Files
- [ ] `.env` file is NOT being committed (should be in .gitignore)
- [ ] `.env.example` exists with placeholder values only
- [ ] No hardcoded passwords in any configuration files

### 2. SSL Certificates
- [ ] No `.p12` files in the commit
- [ ] No `.kdb` files in the commit
- [ ] No `.sth` files in the commit
- [ ] No `.pem` or `.key` files in the commit
- [ ] All SSL directories are properly ignored

### 3. User Data
- [ ] `mq_promoter/static/users` file is NOT being committed
- [ ] `mq_promoter/static/groups` file is NOT being committed

### 4. Logs and Temporary Files
- [ ] `logs/` directory is NOT being committed
- [ ] No `*.log` files in the commit
- [ ] No performance test results (`perf_results_*.json`)

### 5. Code Review
- [ ] No hardcoded passwords in Python files
- [ ] No hardcoded secrets in Docker files
- [ ] No hardcoded credentials in YAML files
- [ ] All sensitive values use environment variables

## 🔍 Verification Commands

Run these commands before pushing:

```bash
# 1. Check what will be committed
git status

# 2. Verify .env is not tracked
git ls-files | grep "\.env$"
# Should return nothing (empty)

# 3. Verify SSL files are not tracked
git ls-files | grep -E '\.(p12|kdb|sth|pem|key)$'
# Should return nothing (empty)

# 4. Check for hardcoded passwords
git grep -i "password\s*=\s*['\"]" -- '*.py' '*.yaml' '*.yml'
# Should only show environment variable references

# 5. Verify user files are not tracked
git ls-files | grep -E 'static/(users|groups)$'
# Should return nothing (empty)

# 6. Check for any secrets
git grep -i "secret.*=.*['\"]" -- '*.py'
# Should only show environment variable references
```

## 📝 Initial Git Setup

If this is your first push:

```bash
# 1. Initialize Git repository (if not already done)
git init

# 2. Add all files (gitignore will exclude sensitive files)
git add .

# 3. Verify what will be committed
git status

# 4. Create initial commit
git commit -m "Initial commit: IBM MQ Cluster with Promoter Application"

# 5. Add remote repository
git remote add origin <your-repository-url>

# 6. Push to remote
git push -u origin main
```

## 🚨 If You Accidentally Committed Secrets

If you accidentally committed sensitive information:

### Option 1: Remove from last commit (if not pushed yet)
```bash
# Remove the file from staging
git rm --cached .env

# Amend the commit
git commit --amend
```

### Option 2: Remove from history (if already pushed)
```bash
# Remove file from all history
git filter-branch --force --index-filter \
  "git rm --cached --ignore-unmatch .env" \
  --prune-empty --tag-name-filter cat -- --all

# Force push (WARNING: This rewrites history)
git push origin --force --all
```

### Option 3: Use BFG Repo-Cleaner (recommended for large repos)
```bash
# Install BFG
# Download from: https://rtyley.github.io/bfg-repo-cleaner/

# Remove passwords from all files
bfg --replace-text passwords.txt

# Clean up
git reflog expire --expire=now --all
git gc --prune=now --aggressive

# Force push
git push origin --force --all
```

**IMPORTANT:** After removing secrets from Git:
1. Rotate all exposed credentials immediately
2. Notify team members to re-clone the repository
3. Update all deployment environments with new credentials

## ✅ Final Verification

Before pushing, confirm:
- [ ] All items in the checklist are verified
- [ ] All verification commands passed
- [ ] README.md is complete and accurate
- [ ] SECURITY.md has been reviewed
- [ ] .env.example contains only placeholders
- [ ] No team member credentials are in the code

## 📚 Additional Resources

- [SECURITY.md](SECURITY.md) - Security guidelines
- [README.md](README.md) - Project documentation
- [.gitignore](.gitignore) - Ignored files list

---

**Remember:** Once something is pushed to Git, assume it's public forever. Always verify before pushing!
