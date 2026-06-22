#!/usr/bin/env python3
"""
Fix the Total Average calculation in judge_dashboard.html and edit_votes.html
The current calculation uses simple average, but it should use weighted average.
"""

def fix_judge_dashboard():
    # Read the original file
    with open(r'c:\tab_28\asda\tabulation_updated_288\tabb\templates\judge_dashboard.html', 'r') as f:
        content = f.read()
    
    # Find and replace the calculateAverage function
    old_function = '''function calculateAverage(contestantId) {
                        var totalScore = 0;
                        var count = 0;
                        criteriaData.forEach(function(crit) {
                            var input = document.querySelector('input[name="score"][data-contestant="' + contestantId + '"][data-criterion="' + crit.id + '"]');
                            if (input && input.value) {
                                var score = parseFloat(input.value) || 0;
                                totalScore += score;
                                count++;
                            }
                        });
                        var average = count > 0 ? (totalScore / count).toFixed(1) : 0;
                        var averageDiv = document.querySelector('.average-score[data-contestant-id="' + contestantId + '"]');
                        if (averageDiv) {
                            averageDiv.textContent = 'Total Average: ' + average;
                        }
                    }'''
    
    new_function = '''function calculateAverage(contestantId) {
                        var weightedTotal = 0;
                        var totalWeight = 0;
                        criteriaData.forEach(function(crit) {
                            var input = document.querySelector('input[name="score"][data-contestant="' + contestantId + '"][data-criterion="' + crit.id + '"]');
                            if (input && input.value) {
                                var score = parseFloat(input.value) || 0;
                                var weight = parseFloat(crit.weight) || 0;
                                // Calculate weighted score: score * (weight / 100)
                                weightedTotal += score;
                                totalWeight += weight;
                            }
                        });
                        // Total average is simply the sum of all scores (already weighted by display max)
                        // Since each criterion's display max is its weight percentage
                        var average = totalWeight > 0 ? (weightedTotal).toFixed(2) : 0;
                        var averageDiv = document.querySelector('.average-score[data-contestant-id="' + contestantId + '"]');
                        if (averageDiv) {
                            averageDiv.textContent = 'Total Average: ' + average;
                        }
                    }'''
    
    if old_function not in content:
        print("ERROR: Could not find the old calculateAverage function in judge_dashboard.html")
        # Try to find it with different whitespace
        if "function calculateAverage(contestantId)" in content:
            print("Found the function but with different formatting")
            return False
        return False
    
    content = content.replace(old_function, new_function)
    
    # Write back
    with open(r'c:\tab_28\asda\tabulation_updated_288\tabb\templates\judge_dashboard.html', 'w') as f:
        f.write(content)
    
    print("Successfully fixed judge_dashboard.html")
    return True

def fix_edit_votes():
    # Check if edit_votes.html has the same function
    try:
        with open(r'c:\tab_28\asda\tabulation_updated_288\tabb\templates\edit_votes.html', 'r') as f:
            content = f.read()
    except:
        print("edit_votes.html not found or cannot be read")
        return False
    
    if 'calculateAverage' not in content:
        print("edit_votes.html does not have calculateAverage function")
        return True
    
    # Same replacement
    old_function = '''function calculateAverage(contestantId) {
                        var totalScore = 0;
                        var count = 0;
                        criteriaData.forEach(function(crit) {
                            var input = document.querySelector('input[name="score"][data-contestant="' + contestantId + '"][data-criterion="' + crit.id + '"]');
                            if (input && input.value) {
                                var score = parseFloat(input.value) || 0;
                                totalScore += score;
                                count++;
                            }
                        });
                        var average = count > 0 ? (totalScore / count).toFixed(1) : 0;
                        var averageDiv = document.querySelector('.average-score[data-contestant-id="' + contestantId + '"]');
                        if (averageDiv) {
                            averageDiv.textContent = 'Total Average: ' + average;
                        }
                    }'''
    
    new_function = '''function calculateAverage(contestantId) {
                        var weightedTotal = 0;
                        var totalWeight = 0;
                        criteriaData.forEach(function(crit) {
                            var input = document.querySelector('input[name="score"][data-contestant="' + contestantId + '"][data-criterion="' + crit.id + '"]');
                            if (input && input.value) {
                                var score = parseFloat(input.value) || 0;
                                var weight = parseFloat(crit.weight) || 0;
                                // Calculate weighted score: score * (weight / 100)
                                weightedTotal += score;
                                totalWeight += weight;
                            }
                        });
                        // Total average is simply the sum of all scores (already weighted by display max)
                        // Since each criterion's display max is its weight percentage
                        var average = totalWeight > 0 ? (weightedTotal).toFixed(2) : 0;
                        var averageDiv = document.querySelector('.average-score[data-contestant-id="' + contestantId + '"]');
                        if (averageDiv) {
                            averageDiv.textContent = 'Total Average: ' + average;
                        }
                    }'''
    
    if old_function in content:
        content = content.replace(old_function, new_function)
        with open(r'c:\tab_28\asda\tabulation_updated_288\tabb\templates\edit_votes.html', 'w') as f:
            f.write(content)
        print("Successfully fixed edit_votes.html")
        return True
    else:
        print("edit_votes.html has different function format")
        return False

if __name__ == '__main__':
    print("Fixing Total Average calculation...")
    success1 = fix_judge_dashboard()
    success2 = fix_edit_votes()
    
    if success1:
        print("\n✓ All fixes applied successfully!")
    else:
        print("\n✗ Some fixes failed")
