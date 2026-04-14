const fs = require('fs');
const path = require('/Users/emredinc/projects/WebThinker-Refactored/.env');

let envFile = fs.readFileSync(path, 'utf-8');

if (!envFile.includes('NEXTAUTH_SECRET')) {
  const secret = require('crypto').randomBytes(32).toString('base64');
  envFile += `\nNEXTAUTH_SECRET="${secret}"\nNEXTAUTH_URL="http://localhost:3000"\n`;
  envFile += `MONGODB_URI="mongodb://localhost:27017/webthinker"\n`;
  fs.writeFileSync(path, envFile);
}
