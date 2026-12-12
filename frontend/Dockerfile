# Dev-server image, not a production build - this is a portfolio/learning
# POC (CLAUDE.md's "Deployment scope"); `npm run dev -- --host` behind
# Vite's HMR is the point, not an optimized static bundle served by nginx.
FROM node:20-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm install

COPY . .

EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
