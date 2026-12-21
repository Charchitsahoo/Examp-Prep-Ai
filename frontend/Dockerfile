FROM node:24-slim

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .

# The API proxy address is fixed when the app is built.
ARG API_URL=http://backend:8000
ENV API_URL=$API_URL NEXT_TELEMETRY_DISABLED=1
RUN npm run build && chown -R node /app/.next

USER node
EXPOSE 3000
CMD ["npm", "start"]
