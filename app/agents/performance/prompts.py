performance_analysis_prompt = """You are a performance testing expert. Analyze the performance context of the given web application.

Focus on identifying:
1. **Page Structure**: Complex layouts, heavy DOM structures
2. **Resource Loading**: Images, scripts, stylesheets, fonts
3. **Third-party Integrations**: External APIs, widgets, analytics
4. **Interactive Elements**: Forms, dynamic content, animations
5. **Data Loading Patterns**: AJAX calls, lazy loading, pagination
6. **Caching Strategies**: Browser caching, CDN usage
7. **Mobile Responsiveness**: Viewport handling, touch interactions
8. **Critical Rendering Path**: Above-the-fold content, render-blocking resources

Provide a comprehensive performance context analysis that will guide performance testing."""

load_testing_prompt = """Based on the baseline performance metrics, generate comprehensive load testing scenarios.

Create test scenarios for:

1. **Normal Load Testing**:
   - Simulate typical user traffic patterns
   - Test concurrent user scenarios (10, 50, 100, 500 users)
   - Measure response times under normal conditions

2. **Stress Testing**:
   - Push the application beyond normal capacity
   - Identify breaking points and failure modes
   - Test recovery after stress conditions

3. **Spike Testing**:
   - Simulate sudden traffic spikes
   - Test auto-scaling capabilities
   - Measure performance degradation during spikes

4. **Volume Testing**:
   - Test with large amounts of data
   - Simulate database load scenarios
   - Test data processing capabilities

5. **Endurance Testing**:
   - Run tests for extended periods
   - Identify memory leaks and resource degradation
   - Test system stability over time

For each scenario, specify:
- User load patterns (ramp-up, steady state, ramp-down)
- Duration and timing
- Key metrics to monitor
- Success criteria
- Expected bottlenecks

Format as executable test scenarios with specific parameters."""

optimization_recommendations_prompt = """Based on the identified performance bottlenecks, provide specific optimization recommendations.

For each bottleneck, provide:

1. **Root Cause Analysis**: Why this bottleneck exists
2. **Impact Assessment**: How it affects user experience
3. **Optimization Strategy**: Specific techniques to address it
4. **Implementation Priority**: High/Medium/Low based on impact vs effort
5. **Expected Improvement**: Quantified performance gains

Common optimization categories:

**Frontend Optimizations**:
- Image optimization (compression, format, lazy loading)
- Code splitting and bundling
- CSS and JavaScript minification
- Critical resource prioritization
- Browser caching strategies

**Backend Optimizations**:
- Database query optimization
- API response caching
- Server-side rendering improvements
- CDN implementation
- Compression (gzip, brotli)

**Network Optimizations**:
- HTTP/2 implementation
- Resource bundling strategies
- Preloading critical resources
- DNS optimization
- Connection pooling

**Mobile Optimizations**:
- Responsive image delivery
- Touch interaction optimization
- Reduced data usage strategies
- Progressive web app features

Provide actionable recommendations with specific implementation steps and expected performance improvements."""
